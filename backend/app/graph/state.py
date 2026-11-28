"""
LangGraph State Definition

This module defines the TypedDict that flows through the LangGraph verification
workflow. Each node reads from and writes to this shared state.

How the state works:
  - `pr_metadata`, `diff_files`, `diff_text` are set once at the start.
  - `initial_findings` holds all findings from the initial LangChain analysis.
  - `current_finding_index` tracks which finding is being processed.
  - `current_finding` holds the finding currently undergoing verification.
  - `current_context` holds retrieved repository context for the current finding.
  - `hard_verification_passed` indicates whether hard checks passed.
  - `llm_verdict` holds the LLM verification result.
  - `retry_count` tracks retries for the current finding (max 2).
  - `retry_notes` accumulates what context was missing in previous attempts.
  - After processing, findings are sorted into verified/refuted/uncertain lists.
"""

from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict

from app.models import Finding, VerificationResult


class VerificationState(TypedDict, total=False):
    """
    The shared state passed between all LangGraph nodes.

    Fields are grouped by lifecycle stage:
      - Input data (set once)
      - Findings (populated after initial analysis)
      - Per-finding verification state (reset for each finding)
      - Output accumulators (grow as findings are processed)
    """

    # ── Input data (set once at start) ──
    owner: str
    repo: str
    base_sha: str
    head_sha: str
    pr_metadata: Dict[str, Any]
    diff_files: List[Dict[str, Any]]
    diff_text: str

    # ── Findings from initial analysis ──
    initial_findings: List[Dict[str, Any]]  # Serialized Finding dicts

    # ── Per-finding verification state (reset for each finding) ──
    current_finding_index: int
    current_finding: Optional[Dict[str, Any]]  # Serialized Finding dict
    current_context: Optional[Dict[str, Any]]  # Repository context
    current_context_text: Optional[str]        # Formatted context for LLM
    hard_verification_passed: Optional[bool]
    hard_verification_reason: Optional[str]
    llm_verdict: Optional[Dict[str, Any]]      # Serialized VerificationResult dict
    retrieval_failed: bool
    retrieval_error: Optional[str]
    retry_count: int
    retry_notes: List[str]

    # One repository context service instance reused for the whole workflow run.
    context_service: Any

    # ── Output accumulators ──
    verified_findings: List[Dict[str, Any]]    # Findings with SUPPORTED verdict
    refuted_findings: List[Dict[str, Any]]     # Findings with REFUTED verdict
    uncertain_findings: List[Dict[str, Any]]   # Findings with INSUFFICIENT_EVIDENCE after max retries
    retried_count: int                         # Total number of retry attempts across all findings
    processing_complete: bool
    error_log: List[str]
