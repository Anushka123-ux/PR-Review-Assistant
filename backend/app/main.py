"""
AI Pull Request Assistant API — Main FastAPI Application

This is the main entry point for the backend. It preserves the existing
endpoints (GET /, GET /health, POST /api/analyze-pr) and integrates the
new LangChain + LangGraph verification workflow.

Flow:
  1. Parse PR URL → Fetch GitHub data → Prepare diff context
  2. Run existing AI analysis (Groq/Gemini/Heuristic) for general report
  3. Run LangChain initial analysis to generate structured findings
  4. Run LangGraph verification workflow on each finding
  5. Combine everything into the response (backward-compatible + new fields)
"""

import os
import sys
import logging
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure backend root is always in sys.path
backend_root = Path(__file__).resolve().parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pr-assistant")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.config import GITHUB_TOKEN, GROQ_API_KEY, GEMINI_API_KEY, redact_secrets
from app.models import (
    PRRequest,
    PRAnalysisResponse,
    RiskItem,
    TestCaseItem,
    Finding,
    VerificationMetrics,
)
from app.services.github_service import parse_github_pr_url, fetch_pr_details
from app.services.diff_service import analyze_affected_modules, prepare_diff_context, extract_changed_files
from app.services.ai_service import analyze_pr_with_ai
from app.agents.pr_analysis_agent import generate_findings_with_langchain
from app.graph.workflow import run_verification_workflow, compute_verification_metrics
from app.services.report_service import build_review_comment, build_verification_report


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Startup: validate critical environment variables (never log secret values) ---
    if GITHUB_TOKEN:
        logger.info("[STARTUP] GITHUB_TOKEN loaded: YES")
    else:
        logger.error(
            "[STARTUP] GITHUB_TOKEN loaded: NO — "
            "GitHub API will make UNAUTHENTICATED requests (rate-limited to 60/hr). "
            "Ensure backend/.env contains GITHUB_TOKEN."
        )

    # Log LangChain / LangGraph availability
    has_ai = bool(GROQ_API_KEY or GEMINI_API_KEY)
    logger.info(f"[STARTUP] AI Provider: {'Groq + Gemini fallback' if GROQ_API_KEY else 'Gemini only' if GEMINI_API_KEY else 'Heuristic only'}")
    logger.info(f"[STARTUP] Verification workflow: {'ENABLED' if has_ai else 'DISABLED (no AI keys)'}")

    yield
    # --- Shutdown (nothing to clean up) ---


app = FastAPI(
    title="AI Pull Request Assistant API",
    version="3.0.0",
    description="AI-powered PR analysis with LangChain + LangGraph verification workflow",
    lifespan=lifespan,
)

# Enable CORS for local dev, configured ALLOWED_ORIGINS, and Render deployments
DEFAULT_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
extra_allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
allowed_origins = list(dict.fromkeys([*DEFAULT_ALLOWED_ORIGINS, *extra_allowed_origins]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    """Basic route to confirm the API is running."""
    return {"message": "AI Pull Request Assistant API is running"}


@app.get("/health")
def health_check():
    """Health check route used by the frontend to verify backend connectivity."""
    token_loaded = bool(GITHUB_TOKEN)
    return {
        "status": "ok",
        "version": "3.0.0",
        "github_token_loaded": token_loaded,
        "github_auth_mode": "authenticated" if token_loaded else "unauthenticated (rate-limited)",
        "ai_provider": "groq" if GROQ_API_KEY else "gemini" if GEMINI_API_KEY else "heuristic",
        "verification_enabled": bool(GROQ_API_KEY or GEMINI_API_KEY),
    }


PR_ANALYSIS_CACHE: dict[str, PRAnalysisResponse] = {}

@app.post("/api/analyze-pr", response_model=PRAnalysisResponse)
async def analyze_pr_endpoint(request: PRRequest):
    """
    Main endpoint: Fetches live PR details from GitHub, generates AI-powered
    analysis, runs LangGraph verification workflow, and returns a comprehensive report.

    The response preserves all original fields (githubUrl, repoName, summary, etc.)
    and adds new verification fields (verifiedFindings, uncertainFindings, etc.).
    """
    raw_url = request.url.strip()
    if not raw_url:
        raise HTTPException(status_code=400, detail="PR URL cannot be empty.")

    # 1. Parse GitHub PR URL
    owner, repo, pr_number = parse_github_pr_url(raw_url)

    # 2. Fetch live GitHub metadata, files, and commits
    gh_data = await fetch_pr_details(owner, repo, pr_number)
    pr = gh_data["pr"]
    files = gh_data["files"]
    commits = gh_data["commits"]
    analysis_warnings: list[str] = list(gh_data.get("warnings") or [])

    # 3. Analyze affected modules, changed files list, and diff context
    affected_modules = analyze_affected_modules(files)
    changed_files = extract_changed_files(files)
    diff_text = prepare_diff_context(files)

    title = pr.get("title") or f"PR #{pr_number}"
    body = pr.get("body") or ""
    author = pr.get("user", {}).get("login", "unknown")
    status = "MERGED" if pr.get("merged") else str(pr.get("state", "open")).capitalize()
    lines_added = pr.get("additions", 0)
    lines_removed = pr.get("deletions", 0)
    files_changed = pr.get("changed_files", len(files))

    # Extract SHAs for repository context retrieval
    base_sha = pr.get("base", {}).get("sha", "")
    head_sha = pr.get("head", {}).get("sha", "")

    cache_key = f"{owner}/{repo}#{pr_number}@{head_sha}"
    if head_sha and cache_key in PR_ANALYSIS_CACHE:
        logger.info("Returning cached analysis for %s", cache_key)
        return PR_ANALYSIS_CACHE[cache_key]

    # 4. Generate existing AI analysis (Groq / Gemini / Heuristic fallback)
    #    This produces the general PR report (summary, risks, test cases, review comment)
    ai_result = await analyze_pr_with_ai(
        title=title,
        body=body,
        author=author,
        repo_name=f"{owner}/{repo}",
        pr_number=pr_number,
        commits=commits,
        files=files,
        diff_text=diff_text,
        lines_added=lines_added,
        lines_removed=lines_removed,
    )

    # 5. Generate structured findings using LangChain
    #    These are specific code issues to be verified
    initial_findings = []
    finding_generation_status = "skipped"
    ai_provider = ai_result.get("provider", "heuristic")
    analysis_mode = "heuristic" if ai_provider == "heuristic" else "ai_unverified"
    verification_status_str = "skipped"
    verification_report = None

    if GROQ_API_KEY or GEMINI_API_KEY:
        try:
            generation = await generate_findings_with_langchain(
                title=title,
                body=body,
                author=author,
                repo_name=f"{owner}/{repo}",
                pr_number=pr_number,
                commits=commits,
                files=files,
                diff_text=diff_text,
                lines_added=lines_added,
                lines_removed=lines_removed,
                with_diagnostics=True,
            )
            # Tests and callers may still supply a plain List[Finding].
            if hasattr(generation, "findings"):
                initial_findings = list(getattr(generation, "findings", None) or [])
                finding_generation_status = getattr(
                    generation,
                    "status",
                    "generated" if initial_findings else "zero_findings",
                )
                for warning in getattr(generation, "warnings", None) or []:
                    if warning:
                        analysis_warnings.append(str(warning))
            else:
                initial_findings = list(generation or [])
                finding_generation_status = "generated" if initial_findings else "zero_findings"

            if not initial_findings:
                verification_status_str = "no_findings"
                status_warnings = {
                    "zero_findings": (
                        "No structured findings were generated: provider analysis completed "
                        "successfully with zero findings; this does not confirm the PR is clean."
                    ),
                    "provider_failure": (
                        "No structured findings were generated: finding providers were unavailable "
                        "or failed; the PR is not confirmed clean."
                    ),
                    "malformed_output": (
                        "No structured findings were generated: provider output was malformed; "
                        "the PR is not confirmed clean."
                    ),
                    "parser_rejection": (
                        "No structured findings were generated: provider items were rejected by "
                        "evidence validation; the PR is not confirmed clean."
                    ),
                }
                analysis_warnings.append(
                    status_warnings.get(
                        finding_generation_status,
                        "No structured findings were generated; the PR is not confirmed clean.",
                    )
                )
            logger.info(
                "Generated %s initial findings for PR #%s (status=%s)",
                len(initial_findings), pr_number, finding_generation_status,
            )
        except Exception as exc:
            logger.error("Finding generation failed: %s", redact_secrets(str(exc))[:300])
            finding_generation_status = "generation_error"
            verification_status_str = "no_findings"
            analysis_warnings.append(
                "Structured finding generation failed; showing the general report only. "
                "The PR is not confirmed clean."
            )

    # 6. Run LangGraph verification workflow on each finding
    if initial_findings and not (base_sha and head_sha):
        analysis_warnings.append(
            "Verification skipped because the base or head commit SHA was unavailable; "
            "generated findings require manual review."
        )

    if initial_findings and base_sha and head_sha:
        try:
            workflow_result = await run_verification_workflow(
                owner=owner,
                repo=repo,
                base_sha=base_sha,
                head_sha=head_sha,
                pr_metadata=pr,
                diff_files=files,
                diff_text=diff_text,
                initial_findings=initial_findings,
            )

            verification_report = build_verification_report(
                workflow_result, len(initial_findings)
            )
            verification_status_str = verification_report.get("verificationStatus", "partial")
            analysis_mode = verification_report.get("analysisMode", analysis_mode)
            workflow_errors = workflow_result.get("error_log") or []
            if workflow_errors:
                analysis_warnings.append(
                    f"Verification completed with {len(workflow_errors)} warning(s); "
                    "check the verification status before relying on findings."
                )
            uncertain_findings = verification_report.get("uncertainFindings") or []
            if any(
                "Verification LLM unavailable" in str(
                    finding.get("verificationReason") or ""
                )
                for finding in uncertain_findings
                if isinstance(finding, dict)
            ):
                analysis_warnings.append(
                    "Verification LLM providers were unavailable; uncertain findings "
                    "were not verified and require manual review."
                )

            logger.info(
                "Verification complete for PR #%s: %s verified, %s uncertain",
                pr_number,
                len(verification_report.get("verifiedFindings", [])),
                len(verification_report.get("uncertainFindings", [])),
            )
        except Exception as exc:
            logger.error("Verification workflow failed: %s", redact_secrets(str(exc))[:300])
            verification_status_str = "failed"
            analysis_warnings.append("Verification workflow failed; findings require manual review.")
            verification_report = {
                "verifiedFindings": [],
                "uncertainFindings": [f.model_dump(by_alias=True) for f in initial_findings],
                "verificationMetrics": compute_verification_metrics(
                    len(initial_findings), [], [], initial_findings, 0
                ).model_dump(by_alias=True),
                "analysisMode": "ai_unverified",
                "verificationStatus": "failed",
            }

    # 7. Build response — normalize risk levels before assigning badge styling.
    # CRITICAL must never fall through to the LOW/green branch.
    risk_badges = {
        "HIGH": "text-[#D68070] bg-[#A34836]/20 border-[#A34836]/40",
        "MEDIUM": "text-[#C6AC8F] bg-[#C6AC8F]/15 border-[#C6AC8F]/35",
        "LOW": "text-[#EAE0D5]/80 bg-[#5E503F]/25 border-[#5E503F]/50",
    }
    risk_items = []
    for risk in ai_result.get("risks", []):
        if not isinstance(risk, dict):
            continue
        level = str(risk.get("level", "LOW")).upper()
        if level == "CRITICAL":
            level = "HIGH"
        if level not in risk_badges:
            level = "MEDIUM"
        risk_items.append(
            RiskItem(
                category=risk.get("category") or "General",
                level=level,
                badgeColor=risk_badges[level],
                text=risk.get("text", ""),
            )
        )

    # Map test cases to TestCaseItem models
    test_case_items = [
        TestCaseItem(
            id=t.get("id", f"TC-{idx+1:02d}"),
            title=t.get("title", f"Test Scenario {idx+1}"),
            scenario=t.get("scenario", ""),
            tag=t.get("tag", "Integration"),
            tagColor="text-[#F9B17A] bg-[#F9B17A]/10 border-[#F9B17A]/30",
            expectedOutcome=t.get("expectedOutcome", ""),
        )
        for idx, t in enumerate(ai_result.get("testCases", []))
    ]

    review_context = {
        "title": title,
        "repo": f"{owner}/{repo}",
        "prNumber": pr_number,
        "status": status,
        "summary": ai_result.get("summary", []),
        "changeType": ai_result.get("changeType", "Enhancement"),
        "filesChanged": files_changed,
        "linesAdded": lines_added,
        "linesRemoved": lines_removed,
        "risks": [risk.model_dump(by_alias=True) for risk in risk_items],
        "testCases": [test.model_dump(by_alias=True) for test in test_case_items],
        "changedFiles": [f.get("filename", "") for f in files],
        "affectedModules": [
            getattr(module, "name", "") for module in affected_modules[:8]
        ],
        "analysisWarnings": analysis_warnings,
        "provider": ai_provider,
        "verificationStatus": verification_status_str,
        "findingGenerationStatus": finding_generation_status,
        "diffText": diff_text,
    }

    review_comment = build_review_comment(
        ai_result.get("reviewComment"),
        verification_report,
        pr_number,
        context=review_context,
    )

    # Build the response with both original and new fields
    response_kwargs = dict(
        githubUrl=pr.get("html_url", raw_url),
        repoName=f"{owner} / {repo}",
        prNumber=str(pr_number),
        title=title,
        author=author,
        status=status,
        summary=ai_result.get("summary", [f"Pull Request #{pr_number} by @{author} in {owner}/{repo}."]),
        changeType=ai_result.get("changeType", "Enhancement"),
        filesChanged=files_changed,
        linesAdded=lines_added,
        linesRemoved=lines_removed,
        estimatedReviewTime=ai_result.get("estimatedReviewTime", "5 min"),
        affectedModules=affected_modules,
        risks=risk_items,
        testCases=test_case_items,
        reviewComment=review_comment,
        changedFiles=changed_files,
        analysisMode=analysis_mode,
        verificationStatus=verification_status_str,
        analysisWarnings=analysis_warnings or None,
    )

    # Add verification data if available
    if verification_report:
        response_kwargs["verifiedFindings"] = verification_report.get("verifiedFindings")
        response_kwargs["uncertainFindings"] = verification_report.get("uncertainFindings")
        response_kwargs["verificationMetrics"] = verification_report.get("verificationMetrics")

    result = PRAnalysisResponse(**response_kwargs)
    if head_sha and analysis_mode != "heuristic":
        PR_ANALYSIS_CACHE[cache_key] = result
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
