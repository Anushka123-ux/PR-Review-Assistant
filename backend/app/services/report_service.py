"""
Report Service — Final Report Aggregation

Combines AI analysis (summary, risks, test cases) with LangGraph verification
results, and builds one honest, developer-facing review comment.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from app.models import VerificationMetrics

logger = logging.getLogger("pr-assistant.report")


PROVIDER_UNAVAILABLE_MARKERS = (
    "Verification LLM unavailable",
    "LLM verification failed",
)

ESCAPED_MARKDOWN_RE = re.compile(r"\\([\\`*_{}[\]()#+\-.!>])")
EMPHASIZED_CALL_RE = re.compile(
    r"\*{1,3}([A-Za-z_][A-Za-z0-9_.]*\([^)\n]*\))\*{1,3}"
)
FUNCTION_CALL_RE = re.compile(r"(?<![\w`])([A-Za-z_][A-Za-z0-9_.]*\([^)\n]*\))")
INLINE_CODE_SPLIT_RE = re.compile(r"(`[^`]*`)")


def _as_count(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _has_provider_unavailable(findings: Any) -> bool:
    """Detect findings whose LLM verdict could not be produced at all."""
    if not isinstance(findings, list):
        return False
    for item in findings:
        if not isinstance(item, dict):
            continue
        reason = str(
            item.get("verificationReason")
            or item.get("verification_reason")
            or ""
        )
        if any(marker in reason for marker in PROVIDER_UNAVAILABLE_MARKERS):
            return True
    return False


def _text(value: Any, limit: int = 200) -> str:
    return " ".join(str(value or "").split())[:limit]


def _as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


NON_EVIDENCE_SYMBOLS = {
    "if", "for", "while", "return", "print", "len", "range", "str", "int",
    "dict", "list", "set", "get", "post", "put", "delete", "error", "info",
    "warning", "assert", "raise", "except", "with", "open", "self", "true",
    "false", "none", "null",
}


def _evidence_terms(context: Dict[str, Any]) -> set[str]:
    """Collect changed paths and symbols that count as real diff evidence."""
    terms: set[str] = set()
    for raw_path in _as_list(context.get("changedFiles")):
        path = str(raw_path or "").replace("\\", "/").strip()
        if not path:
            continue
        terms.add(path.lower())
        terms.add(path.rstrip("/").rsplit("/", 1)[-1].lower())

    diff_text = str(context.get("diffText") or "")
    for raw_line in diff_text.splitlines():
        line = raw_line[1:] if raw_line.startswith("+") and not raw_line.startswith("+++") else raw_line
        definition = re.search(r"\b(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]+)", line)
        if definition and len(definition.group(1)) >= 3:
            terms.add(definition.group(1).lower())
        for symbol in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\s*\(", line):
            if symbol.lower() not in NON_EVIDENCE_SYMBOLS:
                terms.add(symbol.lower())
    return {term for term in terms if term}


def _has_diff_evidence(text: Any, context: Dict[str, Any]) -> bool:
    """Only promote risk/test text that names a changed path or diff symbol."""
    lowered = str(text or "").lower()
    if not lowered:
        return False
    return any(term in lowered for term in _evidence_terms(context))


def _finding_label(item: Any) -> str:
    if not isinstance(item, dict):
        return "Untitled finding"
    title = _text(item.get("title") or item.get("name"), 120) or "Untitled finding"
    file_path = _text(
        item.get("filePath") or item.get("file_path") or item.get("filename"),
        120,
    )
    line_start = item.get("lineStart") or item.get("line_start")
    location = file_path or "unknown file"
    if line_start:
        location = f"{location}:{line_start}"
    return f"{title} ({location})"


def normalize_review_markdown(content: Any) -> str:
    """Unescape provider Markdown and render function calls as inline code.

    The same normalized string is used for the rendered review and for copied
    Markdown, so identifiers such as ``normalize_class()`` never appear with
    backslash escapes or literal emphasis markers.
    """
    if not isinstance(content, str):
        return ""

    in_fence = False
    normalized_lines: List[str] = []
    for line in content.split("\n"):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            normalized_lines.append(line)
            continue
        if in_fence:
            normalized_lines.append(line)
            continue

        unescaped = ESCAPED_MARKDOWN_RE.sub(r"\1", line)
        unemphasized = EMPHASIZED_CALL_RE.sub(r"`\1`", unescaped)
        parts = INLINE_CODE_SPLIT_RE.split(unemphasized)
        for index, part in enumerate(parts):
            if index % 2 == 0:
                parts[index] = FUNCTION_CALL_RE.sub(r"`\1`", part)
        normalized_lines.append("".join(parts))

    return "\n".join(normalized_lines)


def build_review_comment(
    generated_comment: Any,
    verification_report: Optional[Dict[str, Any]],
    pr_number: int,
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """Build a substantive review that is consistent with the supplied evidence.

    Generated LLM review text is intentionally not copied through: it may be
    empty, generic, or an unsupported approval. The final review is assembled
    from actual PR context, findings, risks, and suggested tests. The legacy
    three-argument call remains supported for backward compatibility.
    """
    del generated_comment  # Never pass through unvalidated approval language.
    context = context or {}
    report = verification_report or {}
    metrics = report.get("verificationMetrics") or {}
    verified = _as_list(report.get("verifiedFindings"))
    uncertain = _as_list(report.get("uncertainFindings"))

    verified_count = _as_count(metrics.get("verifiedCount"))
    refuted_count = _as_count(metrics.get("refutedCount"))
    uncertain_count = _as_count(metrics.get("uncertainCount"))
    provider_unavailable = _has_provider_unavailable(uncertain)
    verification_status = _text(
        context.get("verificationStatus")
        or report.get("verificationStatus")
        or "unavailable",
        40,
    )

    title = _text(context.get("title"), 200) or f"PR #{pr_number}"
    repo = _text(context.get("repo") or context.get("repoName"), 120)
    change_type = _text(context.get("changeType") or context.get("change_type"), 60)
    summary = _as_list(context.get("summary"))
    files_changed = _as_count(context.get("filesChanged"))
    lines_added = _as_count(context.get("linesAdded"))
    lines_removed = _as_count(context.get("linesRemoved"))
    risks = _as_list(context.get("risks"))
    test_cases = _as_list(context.get("testCases"))

    # Overall Assessment --------------------------------------------------
    if summary:
        assessment = " ".join(_text(item, 240) for item in summary[:2])
    else:
        assessment = f"Pull request #{pr_number} changes {files_changed} file(s)."
        if title:
            assessment = f"{title}. {assessment}"
    if change_type:
        assessment = f"{assessment} Classified as {change_type.lower()}."
    if repo:
        assessment = f"{assessment} Repository: {repo}."
    if files_changed or lines_added or lines_removed:
        assessment = (
            f"{assessment} Diff scope: {files_changed} file(s), "
            f"+{lines_added}/-{lines_removed} lines."
        )

    # Key Observations ----------------------------------------------------
    observations: List[str] = []
    for item in verified[:5]:
        severity = _text(
            (item.get("severity") if isinstance(item, dict) else None) or "MEDIUM",
            20,
        ).upper()
        observations.append(f"- {_finding_label(item)} — {severity}, internal verification supports this finding.")
    if verified_count > len(verified[:5]):
        observations.append(f"- …and {verified_count - len(verified[:5])} more supported finding(s).")
    for item in uncertain[:3]:
        observations.append(f"- {_finding_label(item)} — uncertain; needs manual review.")
    if uncertain_count > len(uncertain[:3]):
        observations.append(f"- …and {uncertain_count - len(uncertain[:3])} more uncertain finding(s).")
    if refuted_count:
        observations.append(f"- {refuted_count} finding(s) were refuted by repository evidence and are not treated as issues.")
    for risk in risks[:4]:
        if not isinstance(risk, dict):
            continue
        level = _text(risk.get("level"), 20).upper() or "MEDIUM"
        text = _text(risk.get("text"), 180)
        if text:
            observations.append(f"- {level} risk: {text}")
    if not observations:
        observations.append(
            "- No actionable code issue was independently supported by the supplied findings; "
            "this is an assessment of the available evidence, not an approval."
        )

    # Recommendations -----------------------------------------------------
    recommendations: List[str] = []
    for item in verified[:3]:
        if not isinstance(item, dict):
            continue
        fix = _text(item.get("suggestedFix") or item.get("suggested_fix"), 220)
        if fix:
            recommendations.append(f"- Address {_finding_label(item)}: {fix}")
    if uncertain:
        recommendations.append(
            "- Manually confirm every uncertain finding against the final code and surrounding call sites."
        )
    for risk in risks[:3]:
        if not isinstance(risk, dict):
            continue
        text = _text(risk.get("text"), 180)
        if text and _has_diff_evidence(text, context):
            recommendations.append(f"- Re-check risk before merge: {text}")
    for test_case in test_cases[:4]:
        if not isinstance(test_case, dict):
            continue
        test_title = _text(test_case.get("title"), 120)
        scenario = _text(test_case.get("scenario"), 240)
        evidence_text = f"{test_title} {scenario}"
        if test_title and _has_diff_evidence(evidence_text, context):
            recommendations.append(f"- Run suggested test: {test_title}.")
    if not recommendations:
        recommendations.append(
            "- Inspect the modified files and run the repository's existing unit and integration checks before merge."
        )

    # Review Outcome ------------------------------------------------------
    incomplete = (
        provider_unavailable
        or verification_status in {"partial", "failed", "no_findings", "skipped", "unavailable"}
    )
    generation_status = _text(context.get("findingGenerationStatus"), 40)
    if provider_unavailable:
        status_note = "Verification providers were unavailable, so no finding was independently verified."
    elif verification_status == "no_findings":
        status_note = (
            "There were no findings to verify, so this review is based on the diff and "
            "generated analysis only; absence of findings does not establish that the PR is safe."
        )
        if generation_status in {
            "provider_failure", "malformed_output", "parser_rejection",
            "generation_error",
        }:
            status_note += (
                f" Finding generation status was {generation_status}; manual review is required."
            )
    elif incomplete:
        status_note = f"Verification is {verification_status}; treat this review as partial."
    else:
        status_note = (
            f"Internal verification is {verification_status}: {verified_count} supported, "
            f"{refuted_count} refuted, {uncertain_count} uncertain."
        )

    warnings = _as_list(context.get("analysisWarnings"))
    if warnings and incomplete:
        status_note = f"{status_note} Analysis warnings were recorded."

    lines = [
        f"### AI Pull Request Review — PR #{pr_number}",
        "",
        "#### Overall Assessment",
        assessment,
        "",
        "#### Key Observations",
        *observations,
        "",
        "#### Recommendations",
        *recommendations,
        "",
        "#### Review Outcome",
        status_note,
        "This review does not approve the pull request. Merge only after the developer "
        "addresses the items above and the required checks pass.",
    ]
    return normalize_review_markdown("\n".join(lines))


def build_verification_report(
    workflow_result: Dict[str, Any],
    total_initial_findings: int,
) -> Dict[str, Any]:
    """
    Transform LangGraph workflow results into the final response fields.

    Returns a dict with verified, uncertain, metrics, analysis mode and status.
    Refuted findings remain in the workflow result for metrics only.
    """
    verified = workflow_result.get("verified_findings", [])
    refuted = workflow_result.get("refuted_findings", [])
    uncertain = workflow_result.get("uncertain_findings", [])
    retried_count = workflow_result.get("retried_count", 0)
    errors = workflow_result.get("error_log", [])

    metrics = VerificationMetrics(
        totalInitial=total_initial_findings,
        verifiedCount=len(verified),
        refutedCount=len(refuted),
        uncertainCount=len(uncertain),
        retriedCount=retried_count,
    )

    has_errors = len(errors) > 0
    processed_count = len(verified) + len(refuted) + len(uncertain)

    provider_unavailable = _has_provider_unavailable(uncertain)

    if total_initial_findings == 0:
        analysis_mode = "ai_unverified"
        verification_status = "no_findings"
    elif provider_unavailable:
        analysis_mode = "ai_unverified"
        verification_status = "partial" if processed_count > 0 else "failed"
    elif processed_count == total_initial_findings and not has_errors:
        analysis_mode = "ai_verified"
        verification_status = "complete"
    elif processed_count > 0:
        analysis_mode = "ai_unverified"
        verification_status = "partial"
    else:
        analysis_mode = "ai_unverified"
        verification_status = "failed" if has_errors else "skipped"

    return {
        "verifiedFindings": verified,
        "uncertainFindings": uncertain,
        "verificationMetrics": metrics.model_dump(by_alias=True),
        "analysisMode": analysis_mode,
        "verificationStatus": verification_status,
    }
