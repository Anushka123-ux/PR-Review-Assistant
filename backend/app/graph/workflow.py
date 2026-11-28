"""
LangGraph Workflow Builder

This module constructs and compiles the LangGraph StateGraph for the
per-finding verification workflow.

The graph processes findings sequentially:
  1. load_next_finding picks the next finding
  2. retrieve_context fetches repository code
  3. hard_verify_finding runs deterministic checks
  4. If hard verification fails → refuted
  5. If hard verification passes → LLM verification
  6. SUPPORTED → keep, REFUTED → drop, INSUFFICIENT → retry (max 2)

The compiled graph is invoked once per PR analysis, iterating through all findings.
"""

import logging
from typing import Any, Dict, List

from langgraph.graph import StateGraph, END

from app.config import redact_secrets
from app.graph.state import VerificationState
from app.services.repository_context_service import RepositoryContextService
from app.graph.nodes import (
    load_next_finding,
    retrieve_context,
    hard_verify_node,
    llm_verify_node,
    handle_supported,
    handle_refuted,
    retry_context_retrieval,
    handle_uncertain,
    finalize_findings,
    should_continue_or_finalize,
    route_after_hard_verify,
    route_after_llm_verify,
)
from app.models import Finding, VerificationMetrics

logger = logging.getLogger("pr-assistant.workflow")


def build_verification_graph() -> StateGraph:
    """
    Construct the LangGraph StateGraph for finding verification.

    Graph structure:
      load_next_finding
        → (conditional: continue or finalize)
        → retrieve_context
        → hard_verify
          → (conditional: passed or failed)
          → llm_verify (if passed)
            → (conditional: SUPPORTED / REFUTED / INSUFFICIENT)
              → handle_supported → load_next_finding
              → handle_refuted → load_next_finding
              → retry_context → retrieve_context (loops back for retry)
              → handle_uncertain → load_next_finding (after max retries)
          → handle_refuted (if hard failed) → load_next_finding
        → finalize_findings → END
    """
    graph = StateGraph(VerificationState)

    # Add all nodes
    graph.add_node("load_next_finding", load_next_finding)
    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("hard_verify", hard_verify_node)
    graph.add_node("llm_verify", llm_verify_node)
    graph.add_node("handle_supported", handle_supported)
    graph.add_node("handle_refuted", handle_refuted)
    graph.add_node("retry_context", retry_context_retrieval)
    graph.add_node("handle_uncertain", handle_uncertain)
    graph.add_node("finalize", finalize_findings)

    # Set entry point
    graph.set_entry_point("load_next_finding")

    # Conditional: after loading, continue or finalize
    graph.add_conditional_edges(
        "load_next_finding",
        should_continue_or_finalize,
        {
            "retrieve_context": "retrieve_context",
            "finalize": "finalize",
        },
    )

    # After context retrieval → hard verify
    graph.add_edge("retrieve_context", "hard_verify")

    # Conditional: after hard verify → LLM verify or refute
    graph.add_conditional_edges(
        "hard_verify",
        route_after_hard_verify,
        {
            "llm_verify": "llm_verify",
            "handle_refuted": "handle_refuted",
            "handle_uncertain": "handle_uncertain",
        },
    )

    # Conditional: after LLM verify → supported, refuted, retry, or uncertain
    graph.add_conditional_edges(
        "llm_verify",
        route_after_llm_verify,
        {
            "handle_supported": "handle_supported",
            "handle_refuted": "handle_refuted",
            "retry": "retry_context",
            "handle_uncertain": "handle_uncertain",
        },
    )

    # After retry → retrieve more context → hard verify again.
    # The commit SHA is immutable; this confirms newly retrieved evidence and
    # keeps the deterministic checks in the loop rather than bypassing them.
    graph.add_edge("retry_context", "retrieve_context")

    # After handling any verdict → load next finding
    graph.add_edge("handle_supported", "load_next_finding")
    graph.add_edge("handle_refuted", "load_next_finding")
    graph.add_edge("handle_uncertain", "load_next_finding")

    # Finalize → END
    graph.add_edge("finalize", END)

    return graph


async def run_verification_workflow(
    owner: str,
    repo: str,
    base_sha: str,
    head_sha: str,
    pr_metadata: Dict[str, Any],
    diff_files: List[Dict[str, Any]],
    diff_text: str,
    initial_findings: List[Finding],
) -> Dict[str, Any]:
    """
    Execute the full verification workflow on all findings.

    Args:
        owner: GitHub repo owner
        repo: GitHub repo name
        base_sha: PR base commit SHA
        head_sha: PR head commit SHA
        pr_metadata: Raw PR metadata from GitHub
        diff_files: List of changed file dicts
        diff_text: Prepared diff text
        initial_findings: List of Finding objects from initial analysis

    Returns:
        Dict with verified_findings, refuted_findings, uncertain_findings,
        retried_count, and error_log.
    """
    if not initial_findings:
        logger.info("No findings to verify — returning empty results")
        return {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        }

    # Serialize findings to dicts for the state
    findings_dicts = [f.model_dump(by_alias=True) for f in initial_findings]

    # Build initial state
    initial_state: VerificationState = {
        "owner": owner,
        "repo": repo,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "pr_metadata": pr_metadata,
        "diff_files": diff_files,
        "diff_text": diff_text,
        "initial_findings": findings_dicts,
        "current_finding_index": 0,
        "current_finding": None,
        "current_context": None,
        "current_context_text": None,
        "hard_verification_passed": None,
        "hard_verification_reason": None,
        "llm_verdict": None,
        "retrieval_failed": False,
        "retrieval_error": None,
        "context_service": RepositoryContextService(owner, repo, base_sha, head_sha),
        "retry_count": 0,
        "retry_notes": [],
        "verified_findings": [],
        "refuted_findings": [],
        "uncertain_findings": [],
        "retried_count": 0,
        "processing_complete": False,
        "error_log": [],
    }

    # Build and compile the graph
    graph = build_verification_graph()
    compiled = graph.compile()

    logger.info(f"Starting verification workflow for {len(initial_findings)} findings")

    # Stream full state snapshots so a node failure still returns completed work.
    last_state: Dict[str, Any] = initial_state
    try:
        async for state_snapshot in compiled.astream(initial_state, stream_mode="values"):
            last_state = state_snapshot
    except Exception as exc:
        message = redact_secrets(str(exc))[:300]
        logger.error("Verification workflow crashed: %s", message)

        processed_ids = set()
        for key in ("verified_findings", "refuted_findings", "uncertain_findings"):
            for item in last_state.get(key) or []:
                if isinstance(item, dict) and item.get("findingId"):
                    processed_ids.add(item["findingId"])

        remaining = [
            finding for finding in findings_dicts
            if finding.get("findingId") not in processed_ids
        ]
        uncertain = list(last_state.get("uncertain_findings") or []) + remaining
        errors = list(last_state.get("error_log") or []) + [f"Workflow error: {message}"]

        return {
            "verified_findings": last_state.get("verified_findings") or [],
            "refuted_findings": last_state.get("refuted_findings") or [],
            "uncertain_findings": uncertain,
            "retried_count": last_state.get("retried_count", 0),
            "error_log": errors,
        }

    return {
        "verified_findings": last_state.get("verified_findings") or [],
        "refuted_findings": last_state.get("refuted_findings") or [],
        "uncertain_findings": last_state.get("uncertain_findings") or [],
        "retried_count": last_state.get("retried_count", 0),
        "error_log": last_state.get("error_log") or [],
    }


def compute_verification_metrics(
    total_initial: int,
    verified: List,
    refuted: List,
    uncertain: List,
    retried_count: int,
) -> VerificationMetrics:
    """Compute verification metrics for the final report."""
    return VerificationMetrics(
        totalInitial=total_initial,
        verifiedCount=len(verified),
        refutedCount=len(refuted),
        uncertainCount=len(uncertain),
        retriedCount=retried_count,
    )
