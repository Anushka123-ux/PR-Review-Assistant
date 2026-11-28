"""
Tests for LangGraph routing, retry logic, and workflow state transitions.
"""

import pytest
from app.graph.nodes import (
    route_after_hard_verify,
    route_after_llm_verify,
    handle_supported,
    handle_refuted,
    handle_uncertain,
    retry_context_retrieval,
)
from app.graph.workflow import compute_verification_metrics


def test_route_after_hard_verify():
    """Test routing based on hard verification pass/fail."""
    state_pass = {"hard_verification_passed": True}
    assert route_after_hard_verify(state_pass) == "llm_verify"

    state_fail = {"hard_verification_passed": False}
    assert route_after_hard_verify(state_fail) == "handle_refuted"


def test_route_after_llm_verify_supported():
    """SUPPORTED verdict routes to handle_supported."""
    state = {"llm_verdict": {"verdict": "SUPPORTED"}}
    assert route_after_llm_verify(state) == "handle_supported"


def test_route_after_llm_verify_refuted():
    """REFUTED verdict routes to handle_refuted."""
    state = {"llm_verdict": {"verdict": "REFUTED"}}
    assert route_after_llm_verify(state) == "handle_refuted"


def test_route_after_llm_verify_retry_and_max_retries():
    """
    INSUFFICIENT_EVIDENCE triggers retry up to MAX_RETRIES (2).
    After 2 retries, it routes to handle_uncertain.
    """
    # Initial attempt: retry_count = 0 -> retry
    state_0 = {"llm_verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}, "retry_count": 0}
    assert route_after_llm_verify(state_0) == "retry"

    # Retry 1: retry_count = 1 -> retry
    state_1 = {"llm_verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}, "retry_count": 1}
    assert route_after_llm_verify(state_1) == "retry"

    # Retry 2 reached max (2): -> handle_uncertain
    state_2 = {"llm_verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}, "retry_count": 2}
    assert route_after_llm_verify(state_2) == "handle_uncertain"


def test_retry_context_retrieval_accumulates_notes():
    """Test that retry node increments count and records missing context."""
    state = {
        "llm_verdict": {"missingContext": "need UserService.login caller"},
        "retry_count": 0,
        "retried_count": 0,
        "retry_notes": [],
    }
    update = retry_context_retrieval(state)
    assert update["retry_count"] == 1
    assert update["retried_count"] == 1
    assert "need UserService.login caller" in update["retry_notes"]


def test_no_duplicate_findings_on_supported():
    """Test that stable finding ID prevents duplicate entries in verified_findings."""
    finding_dict = {"findingId": "F-UNIQUE-1", "title": "Test Finding"}
    state = {
        "current_finding": finding_dict,
        "llm_verdict": {"reasoning": "Confirmed"},
        "verified_findings": [finding_dict],
        "current_finding_index": 0,
    }
    update = handle_supported(state)
    # Length should still be 1, no duplicate added
    assert len(update["verified_findings"]) == 1


def test_refuted_findings_excluded_from_verified():
    """Test that refuted findings are tracked separately and not in verified findings."""
    finding_dict = {"findingId": "F-REFUTED-1", "title": "False Positive"}
    state = {
        "current_finding": finding_dict,
        "hard_verification_reason": "Snippet does not match",
        "llm_verdict": None,
        "refuted_findings": [],
        "current_finding_index": 0,
    }
    update = handle_refuted(state)
    assert len(update["refuted_findings"]) == 1
    assert update["refuted_findings"][0]["verificationStatus"] == "REFUTED"


def test_uncertain_findings_retained_with_manual_review_warning():
    """Test that uncertain findings are kept in uncertain_findings with manual review note."""
    finding_dict = {"findingId": "F-UNCERTAIN-1", "title": "Ambiguous Behavior"}
    state = {
        "current_finding": finding_dict,
        "llm_verdict": {"reasoning": "Could not confirm caller invariants"},
        "uncertain_findings": [],
        "current_finding_index": 0,
    }
    update = handle_uncertain(state)
    assert len(update["uncertain_findings"]) == 1
    assert update["uncertain_findings"][0]["verificationStatus"] == "INSUFFICIENT_EVIDENCE"
    assert "Manual review recommended" in update["uncertain_findings"][0]["verificationReason"]


def test_compute_verification_metrics():
    """Test accurate computation of verification metrics."""
    metrics = compute_verification_metrics(
        total_initial=6,
        verified=[{"findingId": "1"}, {"findingId": "2"}],
        refuted=[{"findingId": "3"}, {"findingId": "4"}, {"findingId": "5"}],
        uncertain=[{"findingId": "6"}],
        retried_count=2,
    )
    assert metrics.total_initial == 6
    assert metrics.verified_count == 2
    assert metrics.refuted_count == 3
    assert metrics.uncertain_count == 1
    assert metrics.retried_count == 2
