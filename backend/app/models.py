"""
Pydantic models for the AI PR Review Assistant.

This file contains:
  1. Original models (PRRequest, ChangedFileItem, AffectedModule, RiskItem, TestCaseItem)
  2. New finding & verification models (Finding, VerificationResult, VerificationMetrics)
  3. Updated PRAnalysisResponse with new optional verification fields

All models use camelCase aliases for JSON serialization to the React frontend.
"""

from typing import List, Optional
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


# ─── Original Models (unchanged) ────────────────────────────────────────────

class PRRequest(BaseModel):
    url: str


class ChangedFileItem(BaseModel):
    filename: str
    status: str = "modified"
    additions: int = 0
    deletions: int = 0
    patch: Optional[str] = ""

    model_config = ConfigDict(populate_by_name=True)


class AffectedModule(BaseModel):
    name: str
    percentage: int
    files_count: int = Field(alias="filesCount")
    color: str = "#F9B17A"

    model_config = ConfigDict(populate_by_name=True)


class RiskItem(BaseModel):
    category: str
    level: str  # "HIGH", "MEDIUM", "LOW"
    badge_color: str = Field(default="text-rose-400 bg-rose-500/10 border-rose-500/30", alias="badgeColor")
    text: str

    model_config = ConfigDict(populate_by_name=True)


class TestCaseItem(BaseModel):
    id: str
    title: str
    scenario: str
    tag: str
    tag_color: str = Field(default="text-[#F9B17A] bg-[#F9B17A]/10 border-[#F9B17A]/30", alias="tagColor")
    expected_outcome: str = Field(alias="expectedOutcome")

    model_config = ConfigDict(populate_by_name=True)


# ─── New Enums for Verification ─────────────────────────────────────────────

class FindingSeverity(str, Enum):
    """Severity levels for code review findings."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class FindingCategory(str, Enum):
    """Categories for code review findings."""
    BUG = "Bug"
    SECURITY = "Security"
    PERFORMANCE = "Performance"
    MAINTAINABILITY = "Maintainability"
    LOGIC = "Logic"
    OTHER = "Other"


class VerificationStatus(str, Enum):
    """Status of a finding's verification lifecycle."""
    PENDING = "PENDING"
    SUPPORTED = "SUPPORTED"
    REFUTED = "REFUTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


# ─── New Finding Model ──────────────────────────────────────────────────────

class Finding(BaseModel):
    """
    A single code review finding produced by LangChain initial analysis.

    Each finding has a stable finding_id so it won't be duplicated during retries.
    The verification_status starts as PENDING and is updated by the LangGraph workflow.
    """
    finding_id: str = Field(alias="findingId")
    title: str
    description: str
    severity: FindingSeverity
    category: FindingCategory
    file_path: str = Field(alias="filePath")
    line_start: Optional[int] = Field(default=None, alias="lineStart")
    line_end: Optional[int] = Field(default=None, alias="lineEnd")
    code_snippet: Optional[str] = Field(default=None, alias="codeSnippet")
    suggested_fix: Optional[str] = Field(default=None, alias="suggestedFix")
    initial_confidence: Optional[float] = Field(default=None, alias="initialConfidence")
    verification_status: VerificationStatus = Field(
        default=VerificationStatus.PENDING, alias="verificationStatus"
    )
    verification_reason: Optional[str] = Field(default=None, alias="verificationReason")

    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


# ─── Verification Result Model ──────────────────────────────────────────────

class VerificationResult(BaseModel):
    """
    Result of verifying a single finding, produced by the verification service.

    The verdict is one of: SUPPORTED, REFUTED, INSUFFICIENT_EVIDENCE.
    """
    finding_id: str = Field(alias="findingId")
    verdict: VerificationStatus
    reasoning: str
    evidence: Optional[str] = None
    verified_file_path: Optional[str] = Field(default=None, alias="verifiedFilePath")
    verified_line_start: Optional[int] = Field(default=None, alias="verifiedLineStart")
    verified_line_end: Optional[int] = Field(default=None, alias="verifiedLineEnd")
    confidence: Optional[float] = None
    missing_context: Optional[str] = Field(default=None, alias="missingContext")
    provider_unavailable: bool = Field(default=False, alias="providerUnavailable")

    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


# ─── Verification Metrics ───────────────────────────────────────────────────

class VerificationMetrics(BaseModel):
    """
    Summary metrics for the verification workflow.
    Displayed in the frontend as a small verification summary panel.
    """
    total_initial: int = Field(alias="totalInitial")
    verified_count: int = Field(alias="verifiedCount")
    refuted_count: int = Field(alias="refutedCount")
    uncertain_count: int = Field(alias="uncertainCount")
    retried_count: int = Field(alias="retriedCount")

    model_config = ConfigDict(populate_by_name=True)


# ─── Updated PRAnalysisResponse ─────────────────────────────────────────────

class PRAnalysisResponse(BaseModel):
    """
    Full API response for POST /api/analyze-pr.

    Preserves all original fields (githubUrl, repoName, etc.) for backward compatibility.
    Adds new optional fields for the verification workflow:
      - verifiedFindings, uncertainFindings, verificationMetrics
      - analysisMode, verificationStatus
    """
    # --- Original fields (kept exactly as before) ---
    github_url: str = Field(alias="githubUrl")
    repo_name: str = Field(alias="repoName")
    pr_number: str = Field(alias="prNumber")
    title: str
    author: str
    status: str
    summary: List[str]
    change_type: str = Field(alias="changeType")
    files_changed: int = Field(alias="filesChanged")
    lines_added: int = Field(alias="linesAdded")
    lines_removed: int = Field(alias="linesRemoved")
    estimated_review_time: str = Field(alias="estimatedReviewTime")
    affected_modules: List[AffectedModule] = Field(alias="affectedModules")
    risks: List[RiskItem]
    test_cases: List[TestCaseItem] = Field(alias="testCases")
    review_comment: str = Field(alias="reviewComment")
    changed_files: List[ChangedFileItem] = Field(default_factory=list, alias="changedFiles")

    # --- New verification fields (optional — absent when running in fallback mode) ---
    verified_findings: Optional[List[Finding]] = Field(default=None, alias="verifiedFindings")
    uncertain_findings: Optional[List[Finding]] = Field(default=None, alias="uncertainFindings")
    verification_metrics: Optional[VerificationMetrics] = Field(default=None, alias="verificationMetrics")
    analysis_mode: Optional[str] = Field(default=None, alias="analysisMode")
    verification_status: Optional[str] = Field(default=None, alias="verificationStatus")
    analysis_warnings: Optional[List[str]] = Field(default=None, alias="analysisWarnings")

    model_config = ConfigDict(populate_by_name=True)
