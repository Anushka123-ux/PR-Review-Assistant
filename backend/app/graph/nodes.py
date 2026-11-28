"""
LangGraph Node Functions

Each node reads from the shared VerificationState and returns only the keys it
updates. The graph remains sequential: load → retrieve → hard verify → LLM
verify → verdict handler → next finding, with at most two context retries.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from app.config import redact_secrets
from app.models import Finding, VerificationStatus
from app.services.repository_context_service import RepositoryContextService
from app.services.verification_service import (
    hard_verify_finding as _hard_verify,
    llm_verify_finding as _llm_verify,
)

logger = logging.getLogger("pr-assistant.graph")

MAX_RETRIES = 2


def _dict_to_finding(d: Dict[str, Any]) -> Finding:
    """Convert a serialized dict back to a Finding model."""
    return Finding(
        findingId=d.get("findingId", d.get("finding_id", "")),
        title=d.get("title", ""),
        description=d.get("description", ""),
        severity=d.get("severity", "MEDIUM"),
        category=d.get("category", "Other"),
        filePath=d.get("filePath", d.get("file_path", "")),
        lineStart=d.get("lineStart", d.get("line_start")),
        lineEnd=d.get("lineEnd", d.get("line_end")),
        codeSnippet=d.get("codeSnippet", d.get("code_snippet")),
        suggestedFix=d.get("suggestedFix", d.get("suggested_fix")),
        initialConfidence=d.get("initialConfidence", d.get("initial_confidence")),
        verificationStatus=d.get("verificationStatus", d.get("verification_status", "PENDING")),
        verificationReason=d.get("verificationReason", d.get("verification_reason")),
    )


def _safe_finding(finding_dict: Any) -> Optional[Finding]:
    """Never let malformed graph state crash a node."""
    if not isinstance(finding_dict, dict):
        logger.warning("Ignoring malformed finding state: %s", type(finding_dict).__name__)
        return None
    try:
        return _dict_to_finding(finding_dict)
    except Exception as exc:
        logger.warning("Could not deserialize finding: %s", redact_secrets(str(exc))[:300])
        return None


# ─── Node 1: Load Next Finding ──────────────────────────────────────────────

def load_next_finding(state: Dict[str, Any]) -> Dict[str, Any]:
    index = state.get("current_finding_index", 0)
    findings = state.get("initial_findings", [])
    if not isinstance(findings, list):
        findings = []

    if index >= len(findings):
        logger.info("All findings processed — finalizing")
        return {"current_finding": None, "processing_complete": True}

    finding = findings[index]
    title = finding.get("title", "untitled") if isinstance(finding, dict) else "untitled"
    logger.info("Loading finding %s/%s: %s", index + 1, len(findings), title)

    return {
        "current_finding": finding,
        "current_finding_index": index,
        "retry_count": 0,
        "retry_notes": [],
        "hard_verification_passed": None,
        "hard_verification_reason": None,
        "llm_verdict": None,
        "current_context": None,
        "current_context_text": None,
        "retrieval_failed": False,
        "retrieval_error": None,
    }


# ─── Node 2: Retrieve Context ───────────────────────────────────────────────

def _retry_search_terms(notes: Any) -> List[str]:
    """Extract useful identifiers/paths from retry notes, not whole sentences."""
    terms: List[str] = []
    if not isinstance(notes, list):
        return terms
    for note in notes:
        if not isinstance(note, str):
            continue
        found = re.findall(r"[A-Za-z_][A-Za-z0-9_./-]{3,}", note)
        for term in found[:8]:
            if term not in terms:
                terms.append(term)
    return terms[:20]


async def retrieve_context(state: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch repository context using one service instance per workflow run."""
    finding = _safe_finding(state.get("current_finding"))
    if not finding:
        return {
            "current_context": {"file_exists": False, "retrieval_failed": True},
            "current_context_text": "No valid finding to verify.",
            "retrieval_failed": True,
            "retrieval_error": "Malformed finding state",
        }

    owner = state.get("owner", "")
    repo = state.get("repo", "")
    base_sha = state.get("base_sha", "")
    head_sha = state.get("head_sha", "")
    diff_files = state.get("diff_files", [])

    context_service = state.get("context_service")
    if context_service is None:
        context_service = RepositoryContextService(owner, repo, base_sha, head_sha)

    try:
        context = await context_service.get_context_for_finding(
            finding_file_path=finding.file_path,
            finding_line_start=finding.line_start,
            finding_line_end=finding.line_end,
            finding_code_snippet=finding.code_snippet,
            finding_title=finding.title,
            diff_files=diff_files,
            additional_search_terms=_retry_search_terms(state.get("retry_notes")) or None,
        )
        context_text = context_service.format_context_for_llm(context, finding.file_path)
        return {
            "current_context": context,
            "current_context_text": context_text,
            "retrieval_failed": False,
            "retrieval_error": None,
        }
    except Exception as exc:
        message = redact_secrets(str(exc))[:300]
        logger.warning("Context retrieval failed for %s: %s", finding.finding_id, message)
        return {
            "current_context": {
                "file_exists": False,
                "retrieval_failed": True,
                "retrieval_error": message,
            },
            "current_context_text": "Repository context could not be retrieved. Manual verification is required.",
            "retrieval_failed": True,
            "retrieval_error": message,
            "error_log": list(state.get("error_log") or []) + [f"Context retrieval failed for {finding.finding_id}: {message}"],
        }


# ─── Node 3: Hard Verify Finding ────────────────────────────────────────────

def hard_verify_node(state: Dict[str, Any]) -> Dict[str, Any]:
    finding = _safe_finding(state.get("current_finding"))
    if not finding:
        return {
            "hard_verification_passed": False,
            "hard_verification_reason": "Malformed finding state",
            "retrieval_failed": True,
            "retrieval_error": "Malformed finding state",
        }

    context = state.get("current_context") or {}
    result = _hard_verify(finding, context, state.get("diff_files") or [])
    logger.info(
        "Hard verification for %s: %s — %s",
        finding.finding_id, "PASSED" if result.passed else "FAILED", result.reason,
    )
    return {
        "hard_verification_passed": result.passed,
        "hard_verification_reason": result.reason,
        "retrieval_failed": bool(context.get("retrieval_failed")),
        "retrieval_error": context.get("retrieval_error"),
    }


# ─── Node 4: LLM Verify Finding ─────────────────────────────────────────────

async def llm_verify_node(state: Dict[str, Any]) -> Dict[str, Any]:
    finding = _safe_finding(state.get("current_finding"))
    if not finding:
        return {"llm_verdict": None}

    try:
        result = await _llm_verify(finding, state.get("current_context_text") or "")
        logger.info("LLM verdict for %s: %s", finding.finding_id, result.verdict)
        return {"llm_verdict": result.model_dump(by_alias=True)}
    except Exception as exc:
        message = redact_secrets(str(exc))[:300]
        logger.error("LLM verification crashed for %s: %s", finding.finding_id, message)
        return {
            "llm_verdict": {
                "findingId": finding.finding_id,
                "verdict": VerificationStatus.INSUFFICIENT_EVIDENCE.value,
                "reasoning": "LLM verification failed; manual review required.",
                "missingContext": "LLM provider error; no further context retry will help.",
                "providerUnavailable": True,
            },
            "error_log": list(state.get("error_log") or []) + [
                f"LLM verify error for {finding.finding_id}: {message}"
            ],
        }


# ─── Node 5-8: Verdict handlers ─────────────────────────────────────────────

def _updated_finding(state: Dict[str, Any], status: str, reason: str) -> Dict[str, Any]:
    finding = state.get("current_finding")
    updated = dict(finding) if isinstance(finding, dict) else {}
    updated["verificationStatus"] = status
    updated["verificationReason"] = str(reason)[:600]
    return updated


def _append_unique(items: Any, finding: Dict[str, Any]) -> List[Dict[str, Any]]:
    result = [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    finding_id = finding.get("findingId", "")
    if not any(item.get("findingId") == finding_id for item in result):
        result.append(finding)
    return result


def handle_supported(state: Dict[str, Any]) -> Dict[str, Any]:
    verdict = state.get("llm_verdict") or {}
    reason = verdict.get("reasoning") or "Verified by LLM"
    updated = _updated_finding(state, "SUPPORTED", reason)
    verified = _append_unique(state.get("verified_findings"), updated)
    logger.info("Finding %s → SUPPORTED (total verified: %s)", updated.get("findingId", ""), len(verified))
    return {
        "verified_findings": verified,
        "current_finding_index": state.get("current_finding_index", 0) + 1,
    }


def handle_refuted(state: Dict[str, Any]) -> Dict[str, Any]:
    hard_reason = state.get("hard_verification_reason") or ""
    verdict = state.get("llm_verdict") or {}
    # A failed hard check is the authoritative reason; stale LLM text from a
    # previous attempt must never be reused.
    if state.get("hard_verification_passed") is False and hard_reason:
        reason = hard_reason
    else:
        reason = verdict.get("reasoning") or hard_reason or "Refuted"
    updated = _updated_finding(state, "REFUTED", reason)
    refuted = _append_unique(state.get("refuted_findings"), updated)
    logger.info("Finding %s → REFUTED (total refuted: %s)", updated.get("findingId", ""), len(refuted))
    return {
        "refuted_findings": refuted,
        "current_finding_index": state.get("current_finding_index", 0) + 1,
    }


def retry_context_retrieval(state: Dict[str, Any]) -> Dict[str, Any]:
    verdict = state.get("llm_verdict") or {}
    missing = verdict.get("missingContext") or verdict.get("missing_context") or ""
    retry_count = state.get("retry_count", 0) + 1
    retried_total = state.get("retried_count", 0) + 1

    notes = [note for note in (state.get("retry_notes") or []) if isinstance(note, str)]
    if missing and isinstance(missing, str):
        notes.append(missing)

    logger.info("Retry %s/%s for finding — missing: %s", retry_count, MAX_RETRIES, missing[:100] if missing else "unknown")

    # Clear previous attempt state so the retry cannot inherit an old verdict.
    return {
        "retry_count": retry_count,
        "retry_notes": notes,
        "retried_count": retried_total,
        "llm_verdict": None,
        "hard_verification_passed": None,
        "hard_verification_reason": None,
        "current_context": None,
        "current_context_text": None,
        "retrieval_failed": False,
        "retrieval_error": None,
    }


def handle_uncertain(state: Dict[str, Any]) -> Dict[str, Any]:
    verdict = state.get("llm_verdict") or {}
    if state.get("retrieval_failed"):
        reason = state.get("retrieval_error") or "Repository context unavailable"
    else:
        reason = verdict.get("reasoning") or "Insufficient evidence after maximum retries"

    updated = _updated_finding(state, "INSUFFICIENT_EVIDENCE", f"{reason} — Manual review recommended.")
    uncertain = _append_unique(state.get("uncertain_findings"), updated)
    logger.info("Finding %s → UNCERTAIN (total uncertain: %s)", updated.get("findingId", ""), len(uncertain))
    return {
        "uncertain_findings": uncertain,
        "current_finding_index": state.get("current_finding_index", 0) + 1,
    }


def finalize_findings(state: Dict[str, Any]) -> Dict[str, Any]:
    logger.info(
        "Finalization: %s verified, %s refuted, %s uncertain",
        len(state.get("verified_findings") or []),
        len(state.get("refuted_findings") or []),
        len(state.get("uncertain_findings") or []),
    )
    return {"processing_complete": True}


# ─── Conditional Edge Functions ──────────────────────────────────────────────

def should_continue_or_finalize(state: Dict[str, Any]) -> str:
    if state.get("processing_complete") or state.get("current_finding") is None:
        return "finalize"
    return "retrieve_context"


def route_after_hard_verify(state: Dict[str, Any]) -> str:
    # A retrieval failure is uncertainty, never deterministic refutation.
    if state.get("retrieval_failed"):
        return "handle_uncertain"
    if state.get("hard_verification_passed"):
        return "llm_verify"
    return "handle_refuted"


def route_after_llm_verify(state: Dict[str, Any]) -> str:
    verdict = state.get("llm_verdict") or {}
    verdict_str = verdict.get("verdict", "INSUFFICIENT_EVIDENCE")

    if verdict.get("providerUnavailable"):
        return "handle_uncertain"
    if verdict_str == "SUPPORTED":
        return "handle_supported"
    if verdict_str == "REFUTED":
        return "handle_refuted"
    if state.get("retry_count", 0) < MAX_RETRIES:
        return "retry"
    return "handle_uncertain"
