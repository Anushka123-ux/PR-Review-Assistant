"""
Tests for Finding, VerificationResult, VerificationMetrics, and PRAnalysisResponse models.
"""

import pytest
from pydantic import ValidationError
from app.models import (
    Finding,
    FindingSeverity,
    FindingCategory,
    VerificationStatus,
    VerificationResult,
    VerificationMetrics,
    PRAnalysisResponse,
    RiskItem,
    TestCaseItem,
    AffectedModule,
    ChangedFileItem,
)
from app.agents.pr_analysis_agent import _generate_finding_id, _parse_findings_from_json


def test_finding_valid_creation():
    """Test creating a valid Finding with camelCase aliases and defaults."""
    finding = Finding(
        findingId="F-12345678",
        title="SQL Injection Vulnerability",
        description="User input is concatenated into raw SQL query",
        severity=FindingSeverity.CRITICAL,
        category=FindingCategory.SECURITY,
        filePath="app/db.py",
        lineStart=45,
        lineEnd=48,
        codeSnippet="cursor.execute('SELECT * FROM users WHERE id = ' + user_id)",
        suggestedFix="Use parameterized query",
        initialConfidence=0.95,
        verificationStatus=VerificationStatus.PENDING,
    )
    assert finding.finding_id == "F-12345678"
    assert finding.severity == FindingSeverity.CRITICAL
    assert finding.verification_status == VerificationStatus.PENDING
    
    # Check serialization with aliases
    dumped = finding.model_dump(by_alias=True)
    assert dumped["findingId"] == "F-12345678"
    assert dumped["filePath"] == "app/db.py"
    assert dumped["lineStart"] == 45


def test_finding_invalid_creation():
    """Test that missing required fields raises ValidationError."""
    with pytest.raises(ValidationError):
        Finding(
            findingId="F-1",
            # missing title, description, severity, category, filePath
        )


def test_stable_finding_id():
    """Test that finding IDs are deterministic and stable across identical inputs."""
    id1 = _generate_finding_id("src/auth.ts", "Missing token validation", 0)
    id2 = _generate_finding_id("src/auth.ts", "Missing token validation", 0)
    id3 = _generate_finding_id("src/auth.ts", "Different title", 0)
    
    assert id1 == id2
    assert id1 != id3
    assert id1.startswith("F-")


def test_parse_findings_rejects_hallucinated_files():
    """Test that initial analysis parser rejects findings for files not in changed files."""
    raw = {
        "findings": [
            {
                "title": "Real issue",
                "description": "Bug in changed file",
                "severity": "HIGH",
                "category": "Bug",
                "file_path": "src/valid.py",
                "line_start": 10,
                "line_end": 12,
                "code_snippet": "x = 1",
                "suggested_fix": "x = 2",
            },
            {
                "title": "Hallucinated issue",
                "description": "Invented file",
                "severity": "CRITICAL",
                "category": "Security",
                "file_path": "nonexistent/ghost.py",
                "line_start": 1,
            }
        ]
    }
    valid_files = ["src/valid.py", "README.md"]
    findings = _parse_findings_from_json(raw, valid_files)
    
    assert len(findings) == 1
    assert findings[0].file_path == "src/valid.py"
    assert findings[0].title == "Real issue"


def test_verification_metrics_calculation():
    """Test verification metrics schema and alias output."""
    metrics = VerificationMetrics(
        totalInitial=5,
        verifiedCount=2,
        refutedCount=2,
        uncertainCount=1,
        retriedCount=3,
    )
    dumped = metrics.model_dump(by_alias=True)
    assert dumped["totalInitial"] == 5
    assert dumped["verifiedCount"] == 2
    assert dumped["refutedCount"] == 2
    assert dumped["uncertainCount"] == 1
    assert dumped["retriedCount"] == 3


def test_pr_analysis_response_backward_compatibility():
    """Test that PRAnalysisResponse preserves all legacy fields and supports new verification fields."""
    response = PRAnalysisResponse(
        githubUrl="https://github.com/owner/repo/pull/1",
        repoName="owner / repo",
        prNumber="1",
        title="Test PR",
        author="alice",
        status="Open",
        summary=["Summary 1", "Summary 2"],
        changeType="Enhancement",
        filesChanged=2,
        linesAdded=50,
        linesRemoved=10,
        estimatedReviewTime="5 min",
        affectedModules=[
            AffectedModule(name="core", percentage=100, filesCount=2)
        ],
        risks=[
            RiskItem(category="General", level="LOW", text="Low risk")
        ],
        testCases=[
            TestCaseItem(id="TC-01", title="Test", scenario="Test scenario", tag="Unit", expectedOutcome="Pass")
        ],
        reviewComment="LGTM!",
        changedFiles=[
            ChangedFileItem(filename="app.py", status="modified", additions=50, deletions=10, patch="@@ -1 +1 @@")
        ],
        # New fields
        verifiedFindings=[],
        uncertainFindings=[],
        verificationMetrics=VerificationMetrics(
            totalInitial=0, verifiedCount=0, refutedCount=0, uncertainCount=0, retriedCount=0
        ),
        analysisMode="ai_verified",
        verificationStatus="complete",
    )

    dumped = response.model_dump(by_alias=True)
    assert "githubUrl" in dumped
    assert "repoName" in dumped
    assert "prNumber" in dumped
    assert "summary" in dumped
    assert "risks" in dumped
    assert "testCases" in dumped
    assert "reviewComment" in dumped
    assert "changedFiles" in dumped
    assert "verifiedFindings" in dumped
    assert "uncertainFindings" in dumped
    assert "verificationMetrics" in dumped
    assert dumped["analysisMode"] == "ai_verified"
