"""
Verification Service — Hard Verification + LLM-Based Verification

This module implements the two-stage verification process:

  1. HARD VERIFICATION (deterministic):
     - Checks if the referenced file exists in the PR / repository
     - Validates line numbers against the actual file
     - Checks if the code snippet matches the actual source code
     - Fast, no LLM tokens spent — rejects obviously invalid findings

  2. LLM VERIFICATION (AI-based):
     - Sends the finding + retrieved code evidence to the verification LLM
     - The LLM evaluates whether the finding is real or hallucinated
     - Returns one of three verdicts: SUPPORTED, REFUTED, INSUFFICIENT_EVIDENCE

The separation ensures we never waste LLM tokens on findings that can be
deterministically proven invalid.
"""

import logging
import re
from typing import Any, Callable, Dict, List, Optional

from app.config import GROQ_API_KEY, GEMINI_API_KEY
from app.models import Finding, VerificationResult, VerificationStatus
from app.services.llm_runtime import (
    VERIFICATION_MAX_OUTPUT_TOKENS,
    call_gemini,
    call_langchain_groq,
    extract_json,
    truncate,
)

logger = logging.getLogger("pr-assistant.verification")

# Verification is internal/secondary. Keep only the evidence needed for a
# SUPPORTED / REFUTED / INSUFFICIENT_EVIDENCE verdict so one finding does not
# consume a large share of the provider's per-minute token budget.
VERIFICATION_CONTEXT_MAX_CHARS = 6000
VERIFICATION_TITLE_MAX_CHARS = 240
VERIFICATION_DESCRIPTION_MAX_CHARS = 900
VERIFICATION_SNIPPET_MAX_CHARS = 1200
VERIFICATION_FIX_MAX_CHARS = 600


# ─── Hard Verification ──────────────────────────────────────────────────────

class HardVerificationResult:
    """Result of deterministic hard verification checks."""
    def __init__(self, passed: bool, reason: str, details: Optional[str] = None):
        self.passed = passed
        self.reason = reason
        self.details = details


def _normalize_code_lines(text: str, strip_diff_markers: bool = False) -> List[str]:
    """Normalize line endings, optional diff +/- markers, and whitespace."""
    normalized_lines: List[str] = []
    for raw_line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if strip_diff_markers:
            if line.startswith(("+++", "---", "@@")):
                continue
            if line.startswith(("+", "-")) and not line.startswith(("++", "--")):
                line = line[1:].strip()
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            normalized_lines.append(line)
    return normalized_lines


def hard_verify_finding(
    finding: Finding,
    repo_context: Dict[str, Any],
    diff_files: List[Dict[str, Any]],
) -> HardVerificationResult:
    """
    Deterministic verification checks. No LLM involved.

    Checks:
      1. Does the referenced file exist in the PR changed files or repository?
      2. Is the filename valid (no suspicious characters)?
      3. If the full file is available, are the line numbers within range?
      4. If a code snippet is provided, does it appear in the actual source?

    Returns HardVerificationResult with passed=True if all checks pass,
    or passed=False with a reason explaining why the finding was rejected.
    """
    file_path = finding.file_path

    # A retrieval failure is not evidence of a bad finding. The graph routes it
    # to uncertain/partial handling instead of treating it as deterministic proof.
    if repo_context.get("retrieval_failed"):
        return HardVerificationResult(
            passed=False,
            reason="CONTEXT_RETRIEVAL_FAILED: repository context could not be fetched",
            details=str(repo_context.get("retrieval_error") or "Unknown retrieval error"),
        )

    # Check 1: Valid filename (no suspicious patterns)
    if not file_path or ".." in file_path or file_path.startswith("/"):
        return HardVerificationResult(
            passed=False,
            reason="REFUTED: Invalid file path format",
            details=f"File path '{file_path}' contains invalid characters or format."
        )

    # Check 2: File exists in PR changed files
    pr_filenames = [f.get("filename", "") for f in diff_files]
    file_in_pr = file_path in pr_filenames

    # Also check if file exists in the retrieved repository context
    file_exists_in_repo = repo_context.get("file_exists", False)

    if not file_in_pr and not file_exists_in_repo:
        return HardVerificationResult(
            passed=False,
            reason="REFUTED: File does not exist",
            details=f"File '{file_path}' was not found in the PR changed files or repository."
        )

    # Check 3: Line number validation (only if full file content is available)
    total_lines = repo_context.get("total_lines", 0)
    if total_lines > 0:
        line_start = finding.line_start
        line_end = finding.line_end

        if line_start is not None:
            if line_start < 1 or line_start > total_lines:
                return HardVerificationResult(
                    passed=False,
                    reason="REFUTED: Invalid line number",
                    details=f"Line {line_start} is out of range (file has {total_lines} lines)."
                )
            if line_end is not None and (line_end < line_start or line_end > total_lines):
                return HardVerificationResult(
                    passed=False,
                    reason="REFUTED: Invalid line range",
                    details=f"Line range {line_start}-{line_end} is invalid (file has {total_lines} lines)."
                )

    # Check 4: Code snippet verification (if snippet provided and file content available)
    if finding.code_snippet and repo_context.get("file_content"):
        snippet_lines = _normalize_code_lines(
            finding.code_snippet, strip_diff_markers=True
        )
        if snippet_lines:
            file_content = repo_context["file_content"]

            diff_patch = ""
            for f in diff_files:
                if f.get("filename") == file_path:
                    diff_patch = f.get("patch", "") or ""
                    break

            raw_file_lines = (
                file_content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            )
            if finding.line_start is not None:
                start_line = max(1, finding.line_start - 25)
                end_line = min(
                    len(raw_file_lines),
                    (finding.line_end or finding.line_start) + 25,
                )
                scoped_file_text = "\n".join(raw_file_lines[start_line - 1:end_line])
            else:
                scoped_file_text = file_content

            normalized_snippet = "\n".join(snippet_lines)
            normalized_scoped_content = "\n".join(
                _normalize_code_lines(scoped_file_text, strip_diff_markers=False)
            )
            normalized_patch = "\n".join(
                _normalize_code_lines(diff_patch, strip_diff_markers=True)
            )

            snippet_found = normalized_snippet in normalized_scoped_content or (
                finding.line_start is None
                and bool(normalized_patch)
                and normalized_snippet in normalized_patch
            )

            if not snippet_found:
                return HardVerificationResult(
                    passed=False,
                    reason="REFUTED: Code snippet does not match source",
                    details=(
                        "The normalized code snippet in the finding does not appear "
                        "near the cited line range in the source file."
                    ),
                )

    # All checks passed
    return HardVerificationResult(
        passed=True,
        reason="Hard verification passed — proceeding to LLM verification",
    )


# ─── LLM Verification ───────────────────────────────────────────────────────

VERIFICATION_SYSTEM_PROMPT = """You are a code verification expert. Your job is to determine whether a reported code issue is REAL or FABRICATED based on the actual source code evidence.

You will receive:
1. A finding (reported code issue) with file path, line numbers, description, and optionally a code snippet.
2. The actual source code from the repository for verification.

Your task: Determine if the finding is supported by the actual code.

RULES:
- Base your verdict ONLY on the provided source code evidence.
- Do NOT invent supporting evidence.
- If the code clearly shows the reported issue, verdict is SUPPORTED.
- If the code clearly contradicts the reported issue (e.g., the alleged bug is already handled), verdict is REFUTED.
- If you cannot determine either way from the available evidence, verdict is INSUFFICIENT_EVIDENCE.
- Distinguish between: actual bugs, potential bugs, style preferences, and speculative concerns.
- Only SUPPORTED findings should be treated as confirmed issues.

Return a JSON object:
{
  "verdict": "SUPPORTED" | "REFUTED" | "INSUFFICIENT_EVIDENCE",
  "reasoning": "Clear explanation of why you reached this verdict",
  "evidence": "Quote the specific code that supports/refutes the finding, or null",
  "confidence": 0.0 to 1.0,
  "missing_context": "What additional code/context would help, or null"
}"""


def _build_verification_prompt(finding: Finding, context_text: str) -> str:
    """Build the verification prompt with finding details and code context."""
    snippet_section = ""
    if finding.code_snippet:
        snippet_section = (
            "\nReported Code Snippet:\n```\n"
            f"{truncate(finding.code_snippet, VERIFICATION_SNIPPET_MAX_CHARS)}\n```"
        )

    line_info = ""
    if finding.line_start:
        line_info = f" (Lines {finding.line_start}"
        if finding.line_end:
            line_info += f"-{finding.line_end}"
        line_info += ")"

    return f"""=== FINDING TO VERIFY ===
Title: {truncate(finding.title, VERIFICATION_TITLE_MAX_CHARS)}
Severity: {finding.severity}
Category: {finding.category}
File: {truncate(finding.file_path, 300)}{line_info}
Description: {truncate(finding.description, VERIFICATION_DESCRIPTION_MAX_CHARS)}
{snippet_section}
Suggested Fix: {truncate(finding.suggested_fix, VERIFICATION_FIX_MAX_CHARS) if finding.suggested_fix else "None provided"}

=== ACTUAL SOURCE CODE EVIDENCE ===
{truncate(context_text, VERIFICATION_CONTEXT_MAX_CHARS)}

Based only on the evidence above, return one verdict from SUPPORTED, REFUTED, INSUFFICIENT_EVIDENCE as compact JSON with short reasoning."""


def _parse_verification_response(
    text: str, finding_id: str
) -> Optional[VerificationResult]:
    """Parse an LLM verification response into a VerificationResult."""
    data = extract_json(text)
    if not isinstance(data, dict):
        return None

    verdict_input = str(data.get("verdict") or data.get("status") or "").strip().upper()
    verdict_map = {
        "SUPPORTED": VerificationStatus.SUPPORTED,
        "TRUE": VerificationStatus.SUPPORTED,
        "CONFIRMED": VerificationStatus.SUPPORTED,
        "REFUTED": VerificationStatus.REFUTED,
        "FALSE": VerificationStatus.REFUTED,
        "INVALID": VerificationStatus.REFUTED,
        "INSUFFICIENT_EVIDENCE": VerificationStatus.INSUFFICIENT_EVIDENCE,
        "INSUFFICIENT": VerificationStatus.INSUFFICIENT_EVIDENCE,
        "UNCERTAIN": VerificationStatus.INSUFFICIENT_EVIDENCE,
    }
    verdict = verdict_map.get(verdict_input)
    if verdict is None:
        logger.warning("Unknown verification verdict %r; treating as insufficient evidence", verdict_input)
        verdict = VerificationStatus.INSUFFICIENT_EVIDENCE

    confidence: Optional[float] = None
    if data.get("confidence") is not None:
        try:
            candidate = float(data["confidence"])
            confidence = candidate if 0.0 <= candidate <= 1.0 else None
        except (TypeError, ValueError):
            confidence = None

    missing_context = data.get("missingContext")
    if missing_context in (None, ""):
        missing_context = data.get("missing_context")

    return VerificationResult(
        findingId=finding_id,
        verdict=verdict,
        reasoning=str(data.get("reasoning") or data.get("reason") or "No reasoning provided"),
        evidence=data.get("evidence"),
        confidence=confidence,
        missingContext=str(missing_context) if missing_context else None,
    )


def _provider_order() -> List[str]:
    """Return configured providers in the established Groq -> Gemini order."""
    providers: List[str] = []
    if GROQ_API_KEY:
        providers.append("groq")
    if GEMINI_API_KEY:
        providers.append("gemini")
    return providers


async def _call_verification_provider(
    provider: str,
    prompt: str,
    parse_fn: Callable[[str], Optional[VerificationResult]],
) -> Optional[VerificationResult]:
    """Call one configured provider; callers decide whether to fall through."""
    if provider == "groq":
        return await call_langchain_groq(
            VERIFICATION_SYSTEM_PROMPT,
            prompt,
            parse_fn=parse_fn,
            max_tokens=VERIFICATION_MAX_OUTPUT_TOKENS,
        )
    if provider == "gemini":
        return await call_gemini(
            VERIFICATION_SYSTEM_PROMPT,
            prompt,
            parse_fn=parse_fn,
            max_tokens=VERIFICATION_MAX_OUTPUT_TOKENS,
        )
    return None


async def llm_verify_finding(
    finding: Finding,
    context_text: str,
) -> VerificationResult:
    """Verify a finding once per configured provider, stopping on first usable verdict."""
    prompt = _build_verification_prompt(finding, context_text)

    def parse_with_id(text: str) -> Optional[VerificationResult]:
        return _parse_verification_response(text, finding.finding_id)

    result: Optional[VerificationResult] = None

    for provider in _provider_order():
        result = await _call_verification_provider(provider, prompt, parse_with_id)
        if result:
            logger.info(
                "Finding %s verified via %s: %s",
                finding.finding_id, provider, result.verdict,
            )
            break

    if not result:
        logger.warning("All verification LLMs failed for %s", finding.finding_id)
        result = VerificationResult(
            findingId=finding.finding_id,
            verdict=VerificationStatus.INSUFFICIENT_EVIDENCE,
            reasoning="Verification LLM unavailable — could not verify this finding.",
            missingContext="LLM provider unavailable; no context retry will help.",
            providerUnavailable=True,
        )

    return result
