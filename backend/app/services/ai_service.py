import sys
from pathlib import Path

# Ensure backend root is always in sys.path
backend_root = Path(__file__).resolve().parent.parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

import logging
import re
from typing import Any, Dict, List, Optional
from app.config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
)
from app.services.llm_runtime import (
    GROQ_MAX_OUTPUT_TOKENS,
    MAX_ANALYSIS_DIFF_CHARS,
    MAX_PROMPT_CHARS,
    call_gemini,
    call_groq_rest,
    extract_json,
    truncate,
)

logger = logging.getLogger("pr-assistant.ai")


SYSTEM_PROMPT = """You are an elite Staff Software Engineer and automated PR reviewer.
Your job is to analyze git pull requests and generate crystal-clear, actionable, and mathematically grounded code review assessments.

Return a strictly valid JSON object matching this schema:
{
  "summary": [
    "High-level architectural intent and what was changed",
    "Key mechanics or internal functions touched",
    "Downstream impact or developer experience outcome"
  ],
  "changeType": "Bug Fix" | "Feature" | "Refactor" | "Security Patch" | "Performance" | "Infrastructure" | "Documentation" | "Enhancement",
  "estimatedReviewTime": "5 min",
  "risks": [
    {
      "category": "Breaking Change" | "Security" | "Performance" | "State Mutation" | "Error Handling" | "Regression Coverage",
      "level": "HIGH" | "MEDIUM" | "LOW",
      "text": "Concrete description of what risk exists and where"
    }
  ],
  "testCases": [
    {
      "id": "TC-01",
      "title": "Specific test title derived from an actual changed file or function",
      "scenario": "Concrete steps tied to the supplied diff, docs, or repository context",
      "tag": "E2E" | "Edge Case" | "Unit" | "Integration" | "Regression" | "Security" | "Documentation" | "Manual Review",
      "expectedOutcome": "Observable result tied to the documented or coded behavior"
    }
  ],
  "reviewComment": "A developer-facing markdown review with exactly these subsections: Overall Assessment, Key Observations, Recommendations, Review Outcome. Be concrete, do not approve the PR, and do not use LGTM."
}

TEST CASE RULES:
- Derive every test from the supplied diff, changed files, functions, or documentation text.
- Documentation-only PRs need checks for behavior vs implementation, examples vs real behavior, and documented edge cases.
- Code PRs need behavior, edge-case, and regression tests tied to the actual changed modules/functions.
- Never emit generic filler such as "Core verification" or "Happy path verification for {change_type}".
- If no meaningful test can be derived, return exactly one item titled "No meaningful test derived from the supplied diff" and explain the limitation.
- In recommendations, render function names as inline code with single backticks; never use asterisks or backslash escapes around code identifiers.
"""


def extract_and_parse_json(text: str) -> Optional[Dict[str, Any]]:
    """Return only a JSON object; arrays and malformed responses are rejected."""
    parsed = extract_json(text)
    return parsed if isinstance(parsed, dict) else None


def estimate_review_time(lines_added: int, lines_removed: int, files_count: int) -> str:
    total_delta = lines_added + lines_removed
    if total_delta < 50 and files_count <= 2:
        return "3 min"
    elif total_delta < 200:
        return "6 min"
    elif total_delta < 500:
        return "12 min"
    elif total_delta < 1500:
        return "20 min"
    else:
        return "35+ min"


def detect_change_type(title: str, commits: List[str]) -> str:
    combined = (str(title) + " " + " ".join(str(c) for c in commits)).lower()

    def matches(*patterns: str) -> bool:
        return any(re.search(pattern, combined) for pattern in patterns)

    if matches(r"\bfix(?:es|ed)?\b", r"\bbug\b", r"\bpatch(?:es)?\b", r"\bissue\b", r"\bresolve(?:d|s)?\b", r"\bhotfix\b"):
        return "Bug Fix"
    if matches(r"\bfeat(?:ure)?\b", r"\badd(?:s|ed)?\b", r"\bsupport\b", r"\bnew\b"):
        return "Feature"
    if matches(r"\brefactor\b", r"\bclean(?:up|\s+up)?\b", r"\breorganize\b", r"\brestructure\b"):
        return "Refactor"
    if matches(r"\bsecurity\b", r"\bcve\b", r"\bauth\b", r"\btoken\b", r"\bsanitize\b", r"\bvulnerability\b"):
        return "Security Patch"
    if matches(r"\bperf\b", r"\bperformance\b", r"\bspeed\b", r"\boptimize(?:d|s)?\b", r"\bcache\b"):
        return "Performance"
    if matches(r"\bdocs?\b", r"\breadme\b", r"\bcomment\b"):
        return "Documentation"
    if matches(r"\bci\b", r"\bcd\b", r"\bdocker\b", r"\bpipeline\b", r"\binfra\b", r"\bbuild\b"):
        return "Infrastructure"
    return "Enhancement"


DOCUMENTATION_FILE_RE = re.compile(
    r"(^|/)(docs?|documentation)(/|$)|\.(md|mdx|rst|txt|adoc)$", re.IGNORECASE
)
CODE_FILE_RE = re.compile(
    r"\.(py|js|jsx|ts|tsx|java|go|rs|rb|php|c|cc|cpp|h|hpp|cs|swift|kt|scala|sql|sh|yml|yaml|json|toml)$",
    re.IGNORECASE,
)
FUNCTION_DEF_RE = re.compile(
    r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\([^)\n]*\)", re.MULTILINE
)
FUNCTION_CALL_RE = re.compile(r"(?<![\w`])([A-Za-z_][A-Za-z0-9_.\-]*\([^)\n]*\))")
GENERIC_TEST_TITLE_RE = re.compile(
    r"^(core verification|happy path verification)(?:\s|$)|^test scenario\s+\d+$",
    re.IGNORECASE,
)
CALL_STOPWORDS = {
    "if", "for", "while", "return", "print", "len", "range", "str", "int",
    "dict", "list", "set", "get", "post", "put", "delete", "error", "info",
    "warning", "assert", "raise", "except", "with", "open", "self",
}


def _file_path(file_entry: Dict[str, Any]) -> str:
    return str((file_entry or {}).get("filename") or "").replace("\\", "/")


def _added_diff_text(diff_text: str) -> str:
    added = []
    for line in str(diff_text or "").splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
    return "\n".join(added)


def _extract_function_calls(text: str) -> List[str]:
    calls: List[str] = []
    for match in FUNCTION_CALL_RE.finditer(str(text or "")):
        candidate = match.group(1).strip()
        name = candidate.split("(", 1)[0]
        if len(name) < 3 or name.lower() in CALL_STOPWORDS:
            continue
        if candidate not in calls:
            calls.append(candidate)
    return calls


def _file_label(files: List[Dict[str, Any]], limit: int = 3) -> str:
    paths = [_file_path(item) for item in files if _file_path(item)]
    return ", ".join(f"`{path}`" for path in paths[:limit]) or "the supplied diff"


def _documentation_topics(files: List[Dict[str, Any]], added: str, body: str, title: str) -> List[str]:
    topics: List[str] = []
    for item in files:
        path = _file_path(item)
        if not path:
            continue
        name = path.rsplit("/", 1)[-1]
        name = re.sub(r"\.[^.]+$", "", name).replace("_", " ").replace("-", " ")
        if name and name not in topics:
            topics.append(name)
    for line in added.splitlines():
        heading = re.match(r"^\s*#{1,6}\s+(.+?)\s*$", line)
        if heading and heading.group(1) not in topics:
            topics.append(heading.group(1))
    first_paragraph = str(body or "").strip().splitlines()
    if first_paragraph and first_paragraph[0] and first_paragraph[0] not in topics:
        topics.append(first_paragraph[0])
    if title and title not in topics:
        topics.append(title)
    return topics[:3]


def _no_meaningful_test_case() -> List[Dict[str, str]]:
    return [{
        "id": "TC-01",
        "title": "No meaningful test derived from the supplied diff",
        "scenario": (
            "The PR metadata and diff did not identify a changed file, function, or "
            "documented behavior that can be tested reliably."
        ),
        "tag": "Manual Review",
        "expectedOutcome": (
            "State this limitation in the review and rely on manual review; do not "
            "invent unrelated test cases."
        ),
    }]


def build_contextual_test_cases(
    title: str,
    body: str,
    commits: List[str],
    files: List[Dict[str, Any]],
    diff_text: str,
    change_type: str,
) -> List[Dict[str, str]]:
    """Derive concrete tests from the supplied diff, files, and repository context."""
    file_items = [item for item in (files or []) if isinstance(item, dict)]
    doc_files = [item for item in file_items if DOCUMENTATION_FILE_RE.search(_file_path(item))]
    code_files = [item for item in file_items if CODE_FILE_RE.search(_file_path(item))]
    added = _added_diff_text(diff_text)
    definitions = [f"{name}()" for name in FUNCTION_DEF_RE.findall(added)]
    calls = list(dict.fromkeys(definitions))
    for call in _extract_function_calls(f"{added}\n{body}"):
        call_name = call.split("(", 1)[0]
        if any(item.startswith(f"{call_name}(") for item in definitions):
            continue
        if call not in calls:
            calls.append(call)
    call_label = ", ".join(f"`{call}`" for call in calls[:3])
    is_documentation_change = (
        str(change_type).strip().lower() == "documentation"
        or (bool(file_items) and not code_files and bool(doc_files))
    )

    if is_documentation_change:
        doc_files_for_context = doc_files or file_items
        file_label = _file_label(doc_files_for_context)
        topics = _documentation_topics(doc_files_for_context, added, body, title)
        topic_label = ", ".join(topics) if topics else "the supplied documentation"
        focus = f"{call_label} in {topic_label}" if call_label else topic_label
        return [
            {
                "id": "TC-01",
                "title": "Verify documented behavior against the implementation",
                "scenario": (
                    f"Compare each behavior claim in {file_label} about {focus} with the "
                    "actual implementation at the PR head revision."
                ),
                "tag": "Documentation",
                "expectedOutcome": (
                    "Documented behavior matches the code; any mismatch is recorded as a review finding."
                ),
            },
            {
                "id": "TC-02",
                "title": "Check documentation examples against real behavior",
                "scenario": (
                    f"Run every example shown in {file_label} for {focus} and compare the "
                    "arguments, return values, commands, and output text with the documented result."
                ),
                "tag": "Integration",
                "expectedOutcome": "Examples execute successfully and their outputs match the documentation.",
            },
            {
                "id": "TC-03",
                "title": "Validate documented edge cases and defaults",
                "scenario": (
                    f"Exercise the boundary conditions, defaults, and error cases described in "
                    f"{file_label} for {focus}."
                ),
                "tag": "Edge Case",
                "expectedOutcome": (
                    "Observed behavior matches the documented limits, defaults, and error text."
                ),
            },
        ]

    if not file_items and not added.strip():
        return _no_meaningful_test_case()

    primary_files = code_files or file_items
    file_label = _file_label(primary_files)
    focus = call_label or file_label
    return [
        {
            "id": "TC-01",
            "title": f"Behavior test for {focus}",
            "scenario": (
                f"Exercise the changed path in {file_label} using representative inputs "
                f"for {focus}, including the PR intent: {truncate(title, 140) or 'the stated change'}."
            ),
            "tag": "Unit",
            "expectedOutcome": "The changed path returns the expected result without unhandled exceptions.",
        },
        {
            "id": "TC-02",
            "title": f"Edge-case test for {focus}",
            "scenario": (
                f"Pass null, empty, and boundary inputs to {focus} in {file_label} and "
                "trigger the error path described by the diff."
            ),
            "tag": "Edge Case",
            "expectedOutcome": "Invalid inputs are handled explicitly with no crashes or silent data loss.",
        },
        {
            "id": "TC-03",
            "title": f"Regression check for {file_label}",
            "scenario": (
                f"Run the existing unit and integration suites covering {file_label} and "
                "its direct callers after the change."
            ),
            "tag": "Regression",
            "expectedOutcome": "All existing tests pass and dependent modules retain their prior behavior.",
        },
    ]


def _is_generic_test_case(item: Dict[str, Any]) -> bool:
    title = str(item.get("title") or "").strip()
    scenario = str(item.get("scenario") or item.get("text") or "").strip().lower()
    return bool(
        GENERIC_TEST_TITLE_RE.match(title)
        or "verify modified files in pr #" in scenario
    )


def _test_case_has_evidence(
    item: Dict[str, Any],
    files: List[Dict[str, Any]],
    diff_text: str,
) -> bool:
    """Keep provider tests only when they name a changed path or diff symbol."""
    haystack = " ".join(
        str(item.get(key) or "")
        for key in ("title", "scenario", "text", "expectedOutcome", "outcome")
    ).lower()
    if not haystack.strip():
        return False

    for file_entry in files or []:
        path = _file_path(file_entry)
        if not path:
            continue
        if path.lower() in haystack or path.rsplit("/", 1)[-1].lower() in haystack:
            return True

    added = _added_diff_text(diff_text)
    symbols = {name.lower() for name in FUNCTION_DEF_RE.findall(added)}
    for call in _extract_function_calls(added):
        name = call.split("(", 1)[0].lower()
        if name not in CALL_STOPWORDS:
            symbols.add(name)
    return any(symbol in haystack for symbol in symbols if symbol)


async def generate_groq_analysis(prompt: str) -> Optional[Dict[str, Any]]:
    """Primary AI provider: Groq REST with bounded attempts and output cap."""
    if not GROQ_API_KEY:
        return None
    parsed = await call_groq_rest(
        SYSTEM_PROMPT,
        prompt,
        parse_fn=extract_and_parse_json,
        max_tokens=GROQ_MAX_OUTPUT_TOKENS,
    )
    if parsed:
        logger.info("Successfully analyzed PR using Groq.")
    return parsed


async def generate_gemini_analysis(prompt: str) -> Optional[Dict[str, Any]]:
    """Secondary AI provider: Gemini SDK then REST, both bounded."""
    if not GEMINI_API_KEY:
        return None
    parsed = await call_gemini(
        SYSTEM_PROMPT,
        prompt,
        parse_fn=extract_and_parse_json,
        max_tokens=GROQ_MAX_OUTPUT_TOKENS,
    )
    if parsed:
        logger.info("Successfully analyzed PR using Gemini.")
    return parsed


def generate_heuristic_analysis(
    title: str,
    body: str,
    author: str,
    repo_name: str,
    pr_number: int,
    commits: List[str],
    files: List[Dict[str, Any]],
    lines_added: int,
    lines_removed: int,
    diff_text: str = "",
) -> Dict[str, Any]:
    """
    Intelligent structural fallback when no LLM key is configured or remote APIs timeout.
    Produces accurate, mathematically derived analysis based on live git metadata.
    """
    change_type = detect_change_type(title, commits)
    review_time = estimate_review_time(lines_added, lines_removed, len(files))

    summary = [
        f"PR #{pr_number} by @{author} focuses on {change_type.lower()} in {repo_name}.",
        f"Modifies {len(files)} file(s) across key modules with +{lines_added} / -{lines_removed} line changes.",
        f"Intent derived from commit history: {commits[0] if commits else (title or 'Standard codebase update')}."
    ]

    risks = []
    if lines_added + lines_removed > 500:
        risks.append({
            "category": "Diff Volume",
            "level": "MEDIUM",
            "text": f"Large diff size ({lines_added + lines_removed} total lines). Consider splitting into atomic PRs to minimize regression risks."
        })

    has_auth_or_db = any(re.search(r"(auth|session|token|db|sql|schema|migrate|crypto|perm)", f.get("filename", ""), re.I) for f in files)
    if has_auth_or_db:
        risks.append({
            "category": "State & Security",
            "level": "HIGH",
            "text": "Contains changes to authentication, security tokens, or data persistence schemas. Verify session invalidation and concurrency locks."
        })
    else:
        risks.append({
            "category": "Regression Coverage",
            "level": "LOW",
            "text": "Ensure existing integration test suites are executed across all modified modules before deployment."
        })

    if len(files) > 10:
        risks.append({
            "category": "Architectural Blast Radius",
            "level": "MEDIUM",
            "text": f"Changes span {len(files)} files. Broad blast radius may introduce unintended side effects across dependent packages."
        })

    primary_file = files[0].get("filename", "core module") if files else "core module"

    test_cases = build_contextual_test_cases(
        title=title,
        body=body,
        commits=commits,
        files=files,
        diff_text=diff_text,
        change_type=change_type,
    )

    review_comment = (
        f"### AI Pull Request Review — PR #{pr_number}\n\n"
        "#### Overall Assessment\n"
        f"This {change_type.lower()} changes {len(files)} file(s) "
        f"(+{lines_added}/-{lines_removed}). Estimated review time: {review_time}.\n\n"
        "#### Key Observations\n"
        f"1. PR title: {truncate(title, 200)}.\n"
        f"2. Primary file to inspect: `{primary_file}`.\n\n"
        "#### Recommendations\n"
        f"- Run integration tests covering `{primary_file}`.\n"
        "- Check error handling and backward compatibility in the modified modules.\n\n"
        "#### Review Outcome\n"
        "Manual review is required before merge. This assessment does not approve the pull request."
    )

    return {
        "summary": summary,
        "changeType": change_type,
        "estimatedReviewTime": review_time,
        "risks": risks,
        "testCases": test_cases,
        "reviewComment": review_comment,
    }


def normalize_ai_output(
    raw: Dict[str, Any],
    title: str,
    body: str,
    author: str,
    repo_name: str,
    pr_number: int,
    commits: List[str],
    files: List[Dict[str, Any]],
    lines_added: int,
    lines_removed: int,
    diff_text: str = "",
) -> Dict[str, Any]:
    """Ensures that the output from any AI provider strictly adheres to our canonical schema."""
    if not isinstance(raw, dict):
        raw = {}

    # Summary
    summary_raw = raw.get("summary")
    if isinstance(summary_raw, list) and summary_raw:
        summary = [str(s) for s in summary_raw if str(s).strip()]
    elif isinstance(summary_raw, str) and summary_raw.strip():
        summary = [summary_raw.strip()]
    else:
        summary = [f"PR #{pr_number} by @{author} in {repo_name}."]

    # Change Type
    change_type = raw.get("changeType") or detect_change_type(title, commits)

    # Review Time
    estimated_review_time = raw.get("estimatedReviewTime") or estimate_review_time(lines_added, lines_removed, len(files))

    # Risks
    risks_raw = raw.get("risks", [])
    risks = []
    if isinstance(risks_raw, list):
        for r in risks_raw:
            if isinstance(r, dict):
                level = str(r.get("level", "LOW")).upper()
                if level == "CRITICAL":
                    level = "HIGH"
                elif level not in {"HIGH", "MEDIUM", "LOW"}:
                    level = "MEDIUM"
                risks.append({
                    "category": r.get("category") or r.get("title") or "General",
                    "level": level,
                    "text": r.get("text") or r.get("description") or "",
                })
            elif isinstance(r, str) and r.strip():
                risks.append({
                    "category": "Risk",
                    "level": "MEDIUM",
                    "text": r.strip(),
                })

    if not risks:
        risks.append({
            "category": "Regression Coverage",
            "level": "LOW",
            "text": "Ensure full test suite is passing before merge.",
        })

    # Test Cases — keep provider specifics, discard generic filler, and fill gaps
    # from the supplied diff so every case points at real changed behavior.
    test_cases_raw = raw.get("testCases", [])
    parsed_cases: List[Dict[str, Any]] = []
    if isinstance(test_cases_raw, list):
        for idx, t in enumerate(test_cases_raw):
            if isinstance(t, dict):
                parsed_cases.append({
                    "id": t.get("id") or f"TC-{idx+1:02d}",
                    "title": t.get("title") or f"Test Scenario {idx+1}",
                    "scenario": t.get("scenario") or t.get("text") or "",
                    "tag": t.get("tag") or "Integration",
                    "expectedOutcome": t.get("expectedOutcome") or t.get("outcome") or "Expected functionality passes.",
                })
            elif isinstance(t, str) and t.strip():
                parsed_cases.append({
                    "id": f"TC-{idx+1:02d}",
                    "title": f"Test Scenario {idx+1}",
                    "scenario": t.strip(),
                    "tag": "Integration",
                    "expectedOutcome": "Test scenario succeeds without error.",
                })

    contextual_cases = build_contextual_test_cases(
        title=title,
        body=body,
        commits=commits,
        files=files,
        diff_text=diff_text,
        change_type=str(change_type),
    )
    has_no_meaningful_case = any(
        str(item.get("title", "")).startswith("No meaningful test") for item in contextual_cases
    )
    test_cases = [
        item for item in parsed_cases
        if not _is_generic_test_case(item)
        and _test_case_has_evidence(item, files, diff_text)
    ]

    if not test_cases:
        test_cases = contextual_cases
    elif not has_no_meaningful_case:
        known_titles = {str(item.get("title", "")).strip().lower() for item in test_cases}
        for item in contextual_cases:
            item_title = str(item.get("title", "")).strip().lower()
            if item_title and item_title not in known_titles:
                test_cases.append(item)
                known_titles.add(item_title)

    # Review Comment
    review_comment_raw = raw.get("reviewComment") or raw.get("reviewCommentMarkdown")
    if isinstance(review_comment_raw, dict):
        review_comment = review_comment_raw.get("markdown", "")
    elif isinstance(review_comment_raw, str):
        review_comment = review_comment_raw
    else:
        review_comment = (
            f"### AI Pull Request Review — PR #{pr_number}\n\n"
            "#### Overall Assessment\n"
            "The provider did not return a usable review comment.\n\n"
            "#### Key Observations\n"
            f"- Pull request #{pr_number} requires manual inspection of its diff.\n\n"
            "#### Recommendations\n"
            "- Review the changed files and run the relevant test suite before merge.\n\n"
            "#### Review Outcome\n"
            "Manual review is required. This assessment does not approve the pull request."
        )

    return {
        "summary": summary,
        "changeType": str(change_type),
        "estimatedReviewTime": str(estimated_review_time),
        "risks": risks,
        "testCases": test_cases,
        "reviewComment": review_comment,
    }


async def analyze_pr_with_ai(
    title: str,
    body: str,
    author: str,
    repo_name: str,
    pr_number: int,
    commits: List[str],
    files: List[Dict[str, Any]],
    diff_text: str,
    lines_added: int,
    lines_removed: int,
) -> Dict[str, Any]:
    """
    Orchestrates comprehensive AI analysis:
    1. Try Groq (openai/gpt-oss-120b) if configured.
    2. Try Gemini (gemini-3.8-flash) if configured.
    3. Fallback to heuristic analysis if keys are missing or requests fail.
    4. Normalize response to ensure strictly valid structure.
    """
    formatted_commits = "\n".join(f"- {c}" for c in commits) if commits else "No commit messages recorded."
    formatted_files = "\n".join(
        f"- {f.get('filename', '')} ({f.get('status', 'modified')}, +{f.get('additions', 0)}/-{f.get('deletions', 0)})"
        for f in files
    ) if files else "No files listed."

    diff_budget = min(MAX_ANALYSIS_DIFF_CHARS, max(4000, MAX_PROMPT_CHARS - 18000))
    prompt = f"""=== PULL REQUEST REVIEW TARGET ===
Repository: {repo_name}
Pull Request: #{pr_number}
Title: {truncate(title, 300)}
Author: @{author}
Total Changes: {len(files)} files changed (+{lines_added} additions, -{lines_removed} deletions)

=== PR DESCRIPTION ===
{truncate(body, 2500) if body and body.strip() else "No PR description provided by author."}

=== COMMIT MESSAGES ({len(commits)} total) ===
{truncate(formatted_commits, 2500)}

=== CHANGED FILES ({len(files)} total) ===
{truncate(formatted_files, 5000)}

=== GIT DIFF PATCHES (bounded) ===
{truncate(diff_text, diff_budget) if diff_text and diff_text.strip() else "[Empty diff or binary modifications only]"}
"""

    raw_analysis = None
    provider_used = "heuristic"

    # Priority 1: Groq (openai/gpt-oss-120b)
    if GROQ_API_KEY:
        raw_analysis = await generate_groq_analysis(prompt)
        if raw_analysis:
            provider_used = "groq"

    # Priority 2: Gemini (gemini-3.8-flash)
    if not raw_analysis and GEMINI_API_KEY:
        raw_analysis = await generate_gemini_analysis(prompt)
        if raw_analysis:
            provider_used = "gemini"

    # Priority 3: Heuristic fallback
    if not raw_analysis:
        logger.info("Using heuristic rule-based analysis (no API key configured or external API unavailable).")
        provider_used = "heuristic"
        raw_analysis = generate_heuristic_analysis(
            title=title,
            body=body,
            author=author,
            repo_name=repo_name,
            pr_number=pr_number,
            commits=commits,
            files=files,
            lines_added=lines_added,
            lines_removed=lines_removed,
            diff_text=diff_text,
        )

    normalized = normalize_ai_output(
        raw=raw_analysis,
        title=title,
        body=body,
        author=author,
        repo_name=repo_name,
        pr_number=pr_number,
        commits=commits,
        files=files,
        lines_added=lines_added,
        lines_removed=lines_removed,
        diff_text=diff_text,
    )
    normalized["provider"] = provider_used
    return normalized
