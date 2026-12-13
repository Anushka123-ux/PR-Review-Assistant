"""
PR Analysis Agent — LangChain-based Initial Analysis

Uses LangChain + Groq (with Gemini fallback) to produce structured findings.
The parser is deliberately tolerant of common model output variations, but it
never fabricates a finding: every accepted finding must resolve to a real file
in the PR and contain a title and description.
"""

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.config import GROQ_API_KEY, GEMINI_API_KEY, redact_secrets
from app.models import Finding, VerificationStatus
from app.services.llm_runtime import (
    FINDINGS_MAX_OUTPUT_TOKENS,
    MAX_ANALYSIS_DIFF_CHARS,
    call_gemini,
    call_langchain_groq,
    extract_json,
    truncate,
)

logger = logging.getLogger("pr-assistant.analysis")


FINDINGS_SYSTEM_PROMPT = """You are a thorough senior software engineer performing an evidence-grounded code review on a GitHub Pull Request.

REVIEW SCOPE:
- Actively inspect the supplied diff for real, concrete issues across:
  1. Bugs and logic flaws (off-by-one, null/undefined dereferences, race conditions, stale state, broken invariants)
  2. Security risks (injection, auth/permission gaps, unvalidated input, secret exposure, unsafe defaults)
  3. Edge cases and error-handling gaps (swallowed exceptions, missing fallbacks, boundary inputs, timeout/retry gaps)
  4. Missing regression test coverage for changed behavior
  5. Maintainability and performance concerns (coupling, duplicated logic, N+1 calls, unbounded loops/memory)
- Whenever the diff contains meaningful code changes, report 2 to 5 concrete, diff-grounded findings (up to 8 max).
- Only return {"findings": []} for truly trivial documentation, formatting, or typo-only changes with no behavioral or code risk.

STRICT EVIDENCE RULES:
- Every finding MUST reference an exact `file_path` as listed in CHANGED FILES.
- Every finding MUST include an exact `line_start` integer line number from the supplied diff hunk (and `line_end` when spanning multiple lines).
- Every finding MUST include an exact `code_snippet` copied verbatim from the supplied diff (never paraphrase or invent code).
- Do not fabricate file names, line numbers, or code snippets.
- Return JSON only, preferably {"findings": [...]}; a bare JSON array is also accepted.
- Do not place explanatory prose before or after the JSON object or array.

Each finding object:
{
  "title": "Short issue title",
  "description": "Concrete explanation of the defect, edge case, risk, or coverage gap grounded in the diff",
  "severity": "CRITICAL | HIGH | MEDIUM | LOW",
  "category": "Bug | Security | Performance | Maintainability | Logic | Other",
  "file_path": "exact/path/from/changed/files",
  "line_start": 42,
  "line_end": 45,
  "code_snippet": "exact verbatim line(s) from the diff",
  "suggested_fix": "concrete actionable remediation"
}
"""


FILE_KEYS = ("file_path", "filePath", "filepath", "filename", "file_name", "file", "path", "location")
TITLE_KEYS = ("title", "name", "issue", "issue_title", "heading", "summary")
DESCRIPTION_KEYS = (
    "description", "issue_description", "details", "explanation", "why", "body",
    "message", "problem", "reason", "impact",
)
SEVERITY_KEYS = ("severity", "level", "priority", "risk_level", "riskLevel")
CATEGORY_KEYS = ("category", "type", "issue_type", "issueType", "kind")
LINE_START_KEYS = (
    "line_start", "lineStart", "startLine", "start_line",
    "line", "line_number", "lineNumber", "lines",
)
LINE_END_KEYS = ("line_end", "lineEnd", "endLine", "end_line")
SNIPPET_KEYS = ("code_snippet", "codeSnippet", "snippet", "code", "offending_code", "offendingCode")
FIX_KEYS = ("suggested_fix", "suggestedFix", "fix", "recommendation", "remediation", "solution")
FINDING_CONTAINER_KEYS = (
    "findings", "issues", "results", "items", "reviewComments", "review_comments",
    "code_issues", "bugs", "errors",
)
MAX_FINDINGS = 8

STATUS_GENERATED = "generated"
STATUS_ZERO_FINDINGS = "zero_findings"
STATUS_PROVIDER_FAILURE = "provider_failure"
STATUS_MALFORMED_OUTPUT = "malformed_output"
STATUS_PARSER_REJECTION = "parser_rejection"
STATUS_SKIPPED = "skipped"


@dataclass
class FindingParseDiagnostics:
    """Non-secret diagnostics for a single provider's finding payload."""
    raw_item_count: int = 0
    skipped_count: int = 0
    skip_reasons: List[str] = field(default_factory=list)
    container_found: bool = False
    empty_container: bool = False
    status: str = STATUS_PARSER_REJECTION

    def record_skip(self, reason: str) -> None:
        self.skipped_count += 1
        if reason not in self.skip_reasons and len(self.skip_reasons) < 5:
            self.skip_reasons.append(reason)

    def reason_text(self) -> str:
        return "; ".join(self.skip_reasons) if self.skip_reasons else "unspecified validation failure"


@dataclass
class ProviderFindingAttempt:
    """Outcome of one configured provider during finding generation."""
    provider: str
    status: str
    findings: List[Finding]
    diagnostics: FindingParseDiagnostics
    warning: Optional[str] = None


@dataclass
class FindingGenerationResult:
    """Outcome of the whole bounded finding-generation attempt."""
    findings: List[Finding]
    status: str
    providers_attempted: List[str]
    warnings: List[str] = field(default_factory=list)
    raw_item_count: int = 0
    skipped_count: int = 0
    skip_reasons: List[str] = field(default_factory=list)


def _build_analysis_prompt(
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
) -> str:
    """Build a bounded prompt for initial PR analysis."""
    formatted_commits = "\n".join(f"- {truncate(c, 200)}" for c in commits[:30]) or "No commits."
    formatted_files = "\n".join(
        f"- {f.get('filename', '')} ({f.get('status', 'modified')}, "
        f"+{f.get('additions', 0)}/-{f.get('deletions', 0)})"
        for f in files[:120]
    ) or "No files."

    return f"""=== PULL REQUEST ===
Repository: {repo_name}
PR #{pr_number}: {truncate(title, 300)}
Author: @{author}
Changes: {len(files)} files (+{lines_added}/-{lines_removed})

=== PR DESCRIPTION ===
{truncate(body, 2000) if body and body.strip() else "No description provided."}

=== COMMITS ({len(commits)}) ===
{truncate(formatted_commits, 1500)}

=== CHANGED FILES ({len(files)}) ===
{truncate(formatted_files, 4000)}

=== DIFF PATCHES (bounded) ===
{truncate(diff_text, MAX_ANALYSIS_DIFF_CHARS) if diff_text and diff_text.strip() else "[No diff patches available]"}

Conduct a thorough senior-level review of the diff above. If there are meaningful code changes, return 2-5 concrete findings with exact file_path, line_start, and verbatim code_snippet from the diff; return {{"findings": []}} only for trivial docs/typo-only updates. Return JSON only, following the schema in the system message."""


def _generate_finding_id(file_path: str, title: str, index: int) -> str:
    """Generate a stable ID from normalized file + title (not output order)."""
    normalized = f"{str(file_path).strip().lower()}::{str(title).strip().lower()}"
    return f"F-{hashlib.md5(normalized.encode('utf-8')).hexdigest()[:8].upper()}"


def _usable_json(text: str) -> Optional[Any]:
    """Provider parse callback: accept only JSON object or array."""
    parsed = extract_json(text)
    return parsed if isinstance(parsed, (dict, list)) else None


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Backward-compatible helper used by older tests."""
    parsed = _usable_json(text)
    if isinstance(parsed, dict):
        return parsed
    if isinstance(parsed, list):
        return {"findings": parsed}
    return None


def _first_value(item: Dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in item and item[key] not in (None, ""):
            return item[key]
    lowered_map = {str(k).strip().lower(): v for k, v in item.items()}
    for key in keys:
        val = lowered_map.get(key.lower())
        if val not in (None, ""):
            return val
    return None


def _coerce_finding_dict(item: Dict[str, Any]) -> Dict[str, Any]:
    """Coerce common minor LLM key/value mismatches before Pydantic validation."""
    coerced = dict(item)
    line_start = _first_value(coerced, LINE_START_KEYS)
    line_end = _first_value(coerced, LINE_END_KEYS)

    # Handle range strings like "14-18" or "L14-L18" in line/lines/line_start
    if isinstance(line_start, str):
        range_match = re.match(r"^\s*L?(\d+)\s*[-–]\s*L?(\d+)\s*$", line_start, re.IGNORECASE)
        if range_match:
            coerced["line_start"] = int(range_match.group(1))
            if line_end in (None, ""):
                coerced["line_end"] = int(range_match.group(2))
    return coerced


def _normalize_path(path: Any, valid_filenames: List[str]) -> Optional[str]:
    """Resolve model-provided paths safely to an actual changed file.

    Common presentation wrappers are removed only when the remaining path
    still resolves to a changed file, so evidence validation stays strict.
    """
    if not path:
        return None

    value = str(path).strip().strip("`\"'")
    value = re.sub(r":\d+(?:\s*[-–]\s*\d+)?$", "", value).strip()
    value = re.sub(r"\s+line\s+\d+\s*$", "", value, flags=re.IGNORECASE).strip()
    value = value.replace("\\", "/")
    value = re.sub(r"^(?:\./|a/|b/)", "", value)
    value = value.lstrip("/")

    if not value or ".." in value.split("/"):
        return None

    normalized_to_original = {
        str(name).strip().replace("\\", "/"): str(name)
        for name in valid_filenames
        if name
    }

    if value in normalized_to_original:
        return normalized_to_original[value]

    matches = [
        original
        for normalized, original in normalized_to_original.items()
        if normalized.endswith("/" + value)
    ]
    return matches[0] if len(matches) == 1 else None


def _as_optional_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        cleaned = re.sub(r"^\s*L", "", value.strip(), flags=re.IGNORECASE)
        match = re.match(r"^(\d+)", cleaned)
        value = match.group(1) if match else cleaned
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 1_000_000 else None


def _validate_category(category: Any) -> str:
    mapping = {
        "bug": "Bug",
        "defect": "Bug",
        "error": "Bug",
        "security": "Security",
        "vulnerability": "Security",
        "auth": "Security",
        "performance": "Performance",
        "perf": "Performance",
        "maintainability": "Maintainability",
        "style": "Maintainability",
        "readability": "Maintainability",
        "refactor": "Maintainability",
        "logic": "Logic",
        "correctness": "Logic",
    }
    value = str(category or "").strip().lower()
    return mapping.get(value, "Other")


def _validate_severity(severity: Any) -> str:
    mapping = {
        "CRITICAL": "CRITICAL",
        "HIGH": "HIGH",
        "MAJOR": "HIGH",
        "ERROR": "HIGH",
        "MEDIUM": "MEDIUM",
        "MODERATE": "MEDIUM",
        "WARN": "MEDIUM",
        "WARNING": "MEDIUM",
        "LOW": "LOW",
        "MINOR": "LOW",
        "INFO": "LOW",
        "NIT": "LOW",
    }
    value = str(severity or "").strip().upper()
    return mapping.get(value, "MEDIUM")


def _unwrap_raw_payload(raw: Any) -> Any:
    """Parse string payloads (including markdown-fenced JSON) into dict/list."""
    if isinstance(raw, str):
        parsed = extract_json(raw)
        return parsed if parsed is not None else raw
    return raw


def _raw_finding_items(raw: Any) -> List[Any]:
    """Return raw candidate items before dict filtering, for diagnostics."""
    raw = _unwrap_raw_payload(raw)
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        lowered = {str(k).strip().lower(): v for k, v in raw.items()}
        for key in FINDING_CONTAINER_KEYS:
            value = raw.get(key) if key in raw else lowered.get(key.lower())
            if isinstance(value, list):
                return value
        if isinstance(raw.get("data"), dict):
            nested = _raw_finding_items(raw["data"])
            if nested:
                return nested
        # A single finding object is still usable.
        if any(key in raw or key.lower() in lowered for key in TITLE_KEYS):
            return [raw]
    return []


def _container_state(raw: Any) -> tuple[bool, bool]:
    """Return ``(container_found, empty_container)`` for a provider payload."""
    raw = _unwrap_raw_payload(raw)
    if isinstance(raw, list):
        return True, len(raw) == 0
    if isinstance(raw, dict):
        lowered = {str(k).strip().lower(): v for k, v in raw.items()}
        for key in FINDING_CONTAINER_KEYS:
            value = raw.get(key) if key in raw else lowered.get(key.lower())
            if isinstance(value, list):
                return True, len(value) == 0
        if isinstance(raw.get("data"), dict):
            return _container_state(raw["data"])
        if any(key in raw or key.lower() in lowered for key in TITLE_KEYS):
            return True, False
    return False, False


def _finding_items(raw: Any) -> List[Dict[str, Any]]:
    """Accept a bare array or common container keys, keeping only objects."""
    return [item for item in _raw_finding_items(raw) if isinstance(item, dict)]


def _parse_findings_with_diagnostics(
    raw: Any,
    valid_filenames: List[str],
) -> tuple[List[Finding], FindingParseDiagnostics]:
    """Parse provider JSON while recording every evidence-validation skip."""
    diagnostics = FindingParseDiagnostics()
    diagnostics.container_found, diagnostics.empty_container = _container_state(raw)
    candidate_items = _raw_finding_items(raw)
    diagnostics.raw_item_count = len(candidate_items)

    if not candidate_items:
        if diagnostics.empty_container:
            diagnostics.status = STATUS_ZERO_FINDINGS
        else:
            diagnostics.status = STATUS_MALFORMED_OUTPUT
            diagnostics.record_skip("no recognized finding list was present")
            logger.warning("No finding list found in LLM response")
        return [], diagnostics

    findings: List[Finding] = []
    seen_ids: set[str] = set()

    for raw_item in candidate_items:
        if not isinstance(raw_item, dict):
            diagnostics.record_skip("finding entry was not a JSON object")
            logger.warning("Skipping finding: entry was not a JSON object")
            continue

        item = _coerce_finding_dict(raw_item)
        raw_path = _first_value(item, FILE_KEYS)
        file_path = _normalize_path(raw_path, valid_filenames)
        title = str(_first_value(item, TITLE_KEYS) or "").strip()
        description = str(_first_value(item, DESCRIPTION_KEYS) or "").strip()

        if not file_path:
            reason = (
                "file path does not match a changed file"
                if raw_path else "file path was missing"
            )
            diagnostics.record_skip(reason)
            logger.warning("Skipping finding: %s", reason)
            continue
        if not title or not description:
            reason = "title or description was missing"
            diagnostics.record_skip(reason)
            logger.warning("Skipping finding: %s", reason)
            continue

        finding_id = _generate_finding_id(file_path, title, 0)
        if finding_id in seen_ids:
            diagnostics.record_skip("duplicate file path and title")
            logger.warning("Skipping finding: duplicate file path and title")
            continue
        seen_ids.add(finding_id)

        line_start = _as_optional_int(_first_value(item, LINE_START_KEYS))
        line_end = _as_optional_int(_first_value(item, LINE_END_KEYS))
        if line_start and line_end and line_end < line_start:
            line_start, line_end = line_end, line_start

        snippet = _first_value(item, SNIPPET_KEYS)
        fix = _first_value(item, FIX_KEYS)

        findings.append(Finding(
            findingId=finding_id,
            title=title[:300],
            description=description[:2000],
            severity=_validate_severity(_first_value(item, SEVERITY_KEYS)),
            category=_validate_category(_first_value(item, CATEGORY_KEYS)),
            filePath=file_path,
            lineStart=line_start,
            lineEnd=line_end,
            codeSnippet=str(snippet)[:2000] if snippet else None,
            suggestedFix=str(fix)[:2000] if fix else None,
            initialConfidence=None,
            verificationStatus=VerificationStatus.PENDING,
            verificationReason=None,
        ))

        if len(findings) >= MAX_FINDINGS:
            break

    diagnostics.status = STATUS_GENERATED if findings else STATUS_PARSER_REJECTION
    if diagnostics.skipped_count:
        logger.warning(
            "Skipped %s malformed or unsupported findings: %s",
            diagnostics.skipped_count,
            diagnostics.reason_text(),
        )
    return findings, diagnostics


def _parse_findings_from_json(
    raw: Any,
    valid_filenames: List[str],
) -> List[Finding]:
    """Backward-compatible parser entry point returning only findings."""
    findings, diagnostics = _parse_findings_with_diagnostics(raw, valid_filenames)
    return findings


async def _call_finding_provider(
    provider: str,
    prompt_text: str,
) -> Optional[Any]:
    """Call one configured provider with the existing bounds and budgets."""
    if provider == "groq":
        return await call_langchain_groq(
            FINDINGS_SYSTEM_PROMPT,
            prompt_text,
            parse_fn=_usable_json,
            max_tokens=FINDINGS_MAX_OUTPUT_TOKENS,
        )
    return await call_gemini(
        FINDINGS_SYSTEM_PROMPT,
        prompt_text,
        parse_fn=_usable_json,
        max_tokens=FINDINGS_MAX_OUTPUT_TOKENS,
    )


async def _attempt_findings_provider(
    provider: str,
    label: str,
    prompt_text: str,
    valid_filenames: List[str],
) -> ProviderFindingAttempt:
    raw_result = await _call_finding_provider(provider, prompt_text)
    empty_diagnostics = FindingParseDiagnostics()

    if raw_result is None:
        return ProviderFindingAttempt(
            provider=provider,
            status=STATUS_PROVIDER_FAILURE,
            findings=[],
            diagnostics=empty_diagnostics,
            warning=f"{label} finding response was unusable or unavailable.",
        )

    logger.info("Generated raw findings using %s", label)
    findings, diagnostics = _parse_findings_with_diagnostics(raw_result, valid_filenames)
    logger.info("Parsed %s valid findings from %s response", len(findings), label)

    if len(findings) == 0:
        if isinstance(raw_result, (dict, list)):
            raw_preview = json.dumps(raw_result, ensure_ascii=False)
        else:
            raw_preview = str(raw_result)
        logger.warning(
            "%s returned 0 valid findings; raw response (first 600 chars): %s",
            label,
            redact_secrets(raw_preview)[:600],
        )

    if findings:
        warning = None
        if diagnostics.skipped_count:
            warning = (
                f"{label} returned {len(findings)} valid finding(s) but skipped "
                f"{diagnostics.skipped_count} item(s): {diagnostics.reason_text()}."
            )
        return ProviderFindingAttempt(
            provider=provider,
            status=STATUS_GENERATED,
            findings=findings,
            diagnostics=diagnostics,
            warning=warning,
        )

    status_messages = {
        STATUS_ZERO_FINDINGS: f"{label} completed successfully with zero findings.",
        STATUS_MALFORMED_OUTPUT: (
            f"{label} output was malformed: {diagnostics.reason_text()}."
        ),
        STATUS_PARSER_REJECTION: (
            f"{label} returned {diagnostics.raw_item_count} finding item(s), but none "
            f"passed evidence validation: {diagnostics.reason_text()}."
        ),
    }
    return ProviderFindingAttempt(
        provider=provider,
        status=diagnostics.status,
        findings=[],
        diagnostics=diagnostics,
        warning=status_messages.get(diagnostics.status),
    )


async def generate_findings_with_langchain(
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
    with_diagnostics: bool = False,
) -> Any:
    """Generate structured findings using bounded Groq then Gemini calls.

    Gemini is now attempted when Groq is unusable or when none of Groq's items
    survive evidence validation. A valid empty result remains a successful
    zero-finding outcome. Provider order, retries, and token budgets are
    unchanged.
    """
    prompt_text = _build_analysis_prompt(
        title, body, author, repo_name, pr_number,
        commits, files, diff_text, lines_added, lines_removed,
    )
    valid_filenames = [f.get("filename", "") for f in files]
    provider_sequence: list[tuple[str, str, bool]] = [
        ("gemini", "Gemini", bool(GEMINI_API_KEY)),
        ("groq", "Groq", bool(GROQ_API_KEY)),
    ]

    attempts: List[ProviderFindingAttempt] = []
    for provider, label, enabled in provider_sequence:
        if not enabled:
            continue
        logger.info("Attempting structured finding generation with %s", label)
        attempt = await _attempt_findings_provider(
            provider, label, prompt_text, valid_filenames
        )
        attempts.append(attempt)
        if attempt.status in {STATUS_GENERATED, STATUS_ZERO_FINDINGS}:
            break

    findings = next(
        (attempt.findings for attempt in attempts if attempt.findings), []
    )
    if findings:
        final_status = STATUS_GENERATED
    elif any(attempt.status == STATUS_ZERO_FINDINGS for attempt in attempts):
        final_status = STATUS_ZERO_FINDINGS
    elif any(attempt.status == STATUS_PARSER_REJECTION for attempt in attempts):
        final_status = STATUS_PARSER_REJECTION
    elif any(attempt.status == STATUS_MALFORMED_OUTPUT for attempt in attempts):
        final_status = STATUS_MALFORMED_OUTPUT
    elif attempts:
        final_status = STATUS_PROVIDER_FAILURE
    else:
        final_status = STATUS_SKIPPED

    warnings = [attempt.warning for attempt in attempts if attempt.warning]
    result = FindingGenerationResult(
        findings=findings,
        status=final_status,
        providers_attempted=[attempt.provider for attempt in attempts],
        warnings=warnings,
        raw_item_count=sum(attempt.diagnostics.raw_item_count for attempt in attempts),
        skipped_count=sum(attempt.diagnostics.skipped_count for attempt in attempts),
        skip_reasons=list(dict.fromkeys(
            reason
            for attempt in attempts
            for reason in attempt.diagnostics.skip_reasons
        )),
    )

    if not findings:
        logger.info(
            "No structured findings generated (status=%s, providers=%s)",
            final_status,
            result.providers_attempted,
        )
    return result if with_diagnostics else result.findings
