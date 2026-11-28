"""End-to-end FastAPI flow with every external service mocked."""

from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app import main as main_module
from app.models import Finding

client = TestClient(main_module.app)

PR_URL = "https://github.com/owner/repo/pull/42"


def github_payload():
    return {
        "pr": {
            "title": "Fix null handling",
            "body": "Validates the user before reading id.",
            "user": {"login": "developer"},
            "state": "open",
            "merged": False,
            "additions": 4,
            "deletions": 1,
            "changed_files": 1,
            "base": {"sha": "a" * 40},
            "head": {"sha": "b" * 40},
            "html_url": PR_URL,
        },
        "files": [
            {
                "filename": "src/auth.py",
                "status": "modified",
                "additions": 4,
                "deletions": 1,
                "patch": "@@ -1,3 +1,6 @@\n+if user is None:\n+    return None\n",
            }
        ],
        "commits": ["fix: validate user"],
        "warnings": ["Commit history unavailable (GitHub status 403); analysis may be incomplete."],
    }


def ai_payload():
    return {
        "summary": ["Adds a null guard."],
        "changeType": "Bug Fix",
        "estimatedReviewTime": "2 min",
        "risks": [
            {
                "category": "Input validation",
                "level": "CRITICAL",
                "text": "Previously dereferenced a null user.",
            }
        ],
        "testCases": [],
        "reviewComment": "LGTM",
        "provider": "gemini",
    }


def verified_finding():
    return Finding(
        findingId="F-E2E-1",
        title="Missing null guard",
        description="The handler dereferenced user before validation.",
        severity="HIGH",
        category="Bug",
        filePath="src/auth.py",
        verificationStatus="SUPPORTED",
        verificationReason="Code confirms the guard is present.",
    )


def install_common_mocks(monkeypatch):
    monkeypatch.setattr(main_module, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(main_module, "fetch_pr_details", AsyncMock(return_value=github_payload()))
    monkeypatch.setattr(main_module, "analyze_pr_with_ai", AsyncMock(return_value=ai_payload()))


def test_mocked_complete_analysis_flow(monkeypatch):
    install_common_mocks(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "generate_findings_with_langchain",
        AsyncMock(return_value=[verified_finding()]),
    )
    monkeypatch.setattr(
        main_module,
        "run_verification_workflow",
        AsyncMock(
            return_value={
                "verified_findings": [verified_finding().model_dump(by_alias=True)],
                "refuted_findings": [],
                "uncertain_findings": [],
                "retried_count": 0,
                "error_log": [],
            }
        ),
    )

    response = client.post("/api/analyze-pr", json={"url": PR_URL})

    assert response.status_code == 200
    data = response.json()
    assert data["verificationStatus"] == "complete"
    assert data["analysisMode"] == "ai_verified"
    assert data["verifiedFindings"][0]["findingId"] == "F-E2E-1"
    assert data["verificationMetrics"]["totalInitial"] == 1
    assert data["analysisWarnings"]
    assert data["risks"][0]["level"] == "HIGH"
    assert "emerald" not in data["risks"][0]["badgeColor"]
    assert data["githubUrl"] == PR_URL
    assert "LGTM" not in data["reviewComment"]
    for heading in (
        "Overall Assessment",
        "Key Observations",
        "Recommendations",
        "Review Outcome",
    ):
        assert heading in data["reviewComment"]
    assert "does not approve the pull request" in data["reviewComment"]


def test_mocked_provider_unavailable_does_not_approve_pr(monkeypatch):
    install_common_mocks(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "analyze_pr_with_ai",
        AsyncMock(return_value={**ai_payload(), "reviewComment": "LGTM!"}),
    )

    finding = verified_finding()
    finding.verification_status = "INSUFFICIENT_EVIDENCE"
    finding.verification_reason = (
        "Verification LLM unavailable — could not verify this finding. "
        "— Manual review recommended."
    )
    monkeypatch.setattr(
        main_module,
        "generate_findings_with_langchain",
        AsyncMock(return_value=[finding]),
    )
    monkeypatch.setattr(
        main_module,
        "run_verification_workflow",
        AsyncMock(
            return_value={
                "verified_findings": [],
                "refuted_findings": [],
                "uncertain_findings": [finding.model_dump(by_alias=True)],
                "retried_count": 0,
                "error_log": [],
            }
        ),
    )

    response = client.post("/api/analyze-pr", json={"url": PR_URL})

    assert response.status_code == 200
    data = response.json()
    assert data["verificationStatus"] == "partial"
    assert data["analysisMode"] == "ai_unverified"
    assert "LGTM" not in data["reviewComment"]
    assert "does not approve the pull request" in data["reviewComment"]
    assert any("providers were unavailable" in warning for warning in data["analysisWarnings"])


def test_mocked_no_findings_does_not_claim_verification(monkeypatch):
    install_common_mocks(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "generate_findings_with_langchain",
        AsyncMock(return_value=[]),
    )

    response = client.post("/api/analyze-pr", json={"url": PR_URL})

    assert response.status_code == 200
    data = response.json()
    assert data["verificationStatus"] == "no_findings"
    assert data["analysisMode"] == "ai_unverified"
    assert not data.get("verifiedFindings")
    assert any("No structured findings" in warning for warning in data["analysisWarnings"])
    assert "LGTM" not in data["reviewComment"]
    assert "no findings to verify" in data["reviewComment"].lower()
    assert "does not approve the pull request" in data["reviewComment"]
