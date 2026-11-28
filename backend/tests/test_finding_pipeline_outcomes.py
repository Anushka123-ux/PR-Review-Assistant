"""Regressions for finding generation outcomes and evidence-grounded reports."""

import re
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.agents import pr_analysis_agent as agent
from app.models import Finding
from app.services import ai_service, llm_runtime, report_service


FILES = [{"filename": "src/auth.py", "status": "modified", "additions": 2, "deletions": 0}]
DIFF = "+def validate_user(user):\n+    return user.id if user else None\n"
PR_URL = "https://github.com/owner/repo/pull/42"


def _raw_finding(title="Missing null guard", path="src/auth.py"):
    return {
        "findings": [{
            "title": title,
            "description": "The handler reads user.id before validating user.",
            "file_path": path,
            "suggested_fix": "Validate user first.",
        }]
    }


def _finding():
    return Finding(
        findingId="F-TEST-1",
        title="Missing null guard",
        description="The handler reads user.id before validating user.",
        severity="HIGH",
        category="Bug",
        filePath="src/auth.py",
        suggestedFix="Validate user first.",
    )


def _github_payload(with_shas=True):
    base = {"sha": "a" * 40} if with_shas else {}
    head = {"sha": "b" * 40} if with_shas else {}
    return {
        "pr": {
            "title": "Fix user validation",
            "body": "Validate the user before reading id.",
            "user": {"login": "developer"},
            "state": "open",
            "merged": False,
            "additions": 2,
            "deletions": 0,
            "changed_files": 1,
            "base": base,
            "head": head,
            "html_url": PR_URL,
        },
        "files": FILES,
        "commits": ["fix: validate user"],
        "warnings": [],
    }


def _ai_payload():
    return {
        "summary": ["Adds a null guard."],
        "changeType": "Bug Fix",
        "estimatedReviewTime": "3 min",
        "risks": [],
        "testCases": [],
        "reviewComment": "LGTM",
        "provider": "groq",
    }


def _install_endpoint_mocks(monkeypatch, generation, with_shas=True):
    monkeypatch.setattr(main_module, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(main_module, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        main_module,
        "fetch_pr_details",
        AsyncMock(return_value=_github_payload(with_shas=with_shas)),
    )
    monkeypatch.setattr(
        main_module,
        "analyze_pr_with_ai",
        AsyncMock(return_value=_ai_payload()),
    )
    monkeypatch.setattr(
        main_module,
        "generate_findings_with_langchain",
        AsyncMock(return_value=generation),
    )


def test_extract_json_returns_full_bare_array_after_explanatory_text():
    raw = (
        "Here are the findings:\n"
        '[{"title":"First","file_path":"a.py","description":"one"},'
        '{"title":"Second","file_path":"b.py","description":"two"}]'
    )

    parsed = llm_runtime.extract_json(raw)

    assert isinstance(parsed, list)
    assert [item["title"] for item in parsed] == ["First", "Second"]
    assert agent._extract_json(raw)["findings"] == parsed


def test_parser_accepts_wrapped_paths_and_exposes_skip_reasons():
    raw = {
        "findings": [
            {
                "title": "Wrapped path",
                "description": "Kept after presentation cleanup.",
                "file_path": "`src/auth.py:42`",
            },
            {
                "title": "Outside path",
                "description": "Must be rejected.",
                "file_path": "../secret.py",
            },
            {
                "title": "Missing description",
                "file_path": "src/auth.py",
            },
        ]
    }

    findings, diagnostics = agent._parse_findings_with_diagnostics(raw, ["src/auth.py"])

    assert [finding.title for finding in findings] == ["Wrapped path"]
    assert findings[0].file_path == "src/auth.py"
    assert diagnostics.raw_item_count == 3
    assert diagnostics.skipped_count == 2
    assert "file path does not match a changed file" in diagnostics.skip_reasons
    assert "title or description was missing" in diagnostics.skip_reasons


@pytest.mark.asyncio
async def test_fallback_runs_after_unusable_first_provider(monkeypatch):
    groq = AsyncMock(return_value=None)
    gemini = AsyncMock(return_value=_raw_finding())
    monkeypatch.setattr(agent, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "call_langchain_groq", groq)
    monkeypatch.setattr(agent, "call_gemini", gemini)

    result = await agent.generate_findings_with_langchain(
        "Fix user validation", "body", "dev", "owner/repo", 42,
        [], FILES, DIFF, 2, 0, with_diagnostics=True,
    )

    groq.assert_awaited_once()
    gemini.assert_awaited_once()
    assert result.status == "generated"
    assert [finding.title for finding in result.findings] == ["Missing null guard"]
    assert result.providers_attempted == ["groq", "gemini"]


@pytest.mark.asyncio
async def test_fallback_runs_when_every_first_provider_item_is_rejected(monkeypatch):
    groq = AsyncMock(return_value={
        "findings": [{
            "title": "Outside path",
            "description": "Cannot be verified against the diff.",
            "file_path": "../secret.py",
        }]
    })
    gemini = AsyncMock(return_value=_raw_finding("Recovered from second provider"))
    monkeypatch.setattr(agent, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "call_langchain_groq", groq)
    monkeypatch.setattr(agent, "call_gemini", gemini)

    result = await agent.generate_findings_with_langchain(
        "Fix user validation", "body", "dev", "owner/repo", 42,
        [], FILES, DIFF, 2, 0, with_diagnostics=True,
    )

    gemini.assert_awaited_once()
    assert result.status == "generated"
    assert [finding.title for finding in result.findings] == ["Recovered from second provider"]
    assert any("none passed evidence validation" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_successful_zero_findings_is_distinct_and_does_not_fallback(monkeypatch):
    groq = AsyncMock(return_value={"findings": []})
    gemini = AsyncMock(return_value=_raw_finding())
    monkeypatch.setattr(agent, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "call_langchain_groq", groq)
    monkeypatch.setattr(agent, "call_gemini", gemini)

    result = await agent.generate_findings_with_langchain(
        "Fix user validation", "body", "dev", "owner/repo", 42,
        [], FILES, DIFF, 2, 0, with_diagnostics=True,
    )

    groq.assert_awaited_once()
    gemini.assert_not_awaited()
    assert result.findings == []
    assert result.status == "zero_findings"
    assert result.providers_attempted == ["groq"]


@pytest.mark.asyncio
async def test_provider_failure_is_distinct_from_zero_findings(monkeypatch):
    groq = AsyncMock(return_value=None)
    gemini = AsyncMock(return_value=None)
    monkeypatch.setattr(agent, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "call_langchain_groq", groq)
    monkeypatch.setattr(agent, "call_gemini", gemini)

    result = await agent.generate_findings_with_langchain(
        "Fix user validation", "body", "dev", "owner/repo", 42,
        [], FILES, DIFF, 2, 0, with_diagnostics=True,
    )

    assert result.status == "provider_failure"
    assert result.providers_attempted == ["groq", "gemini"]
    assert all("unusable or unavailable" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_malformed_output_is_distinct_and_falls_back(monkeypatch):
    groq = AsyncMock(return_value={"unexpected": "shape"})
    gemini = AsyncMock(return_value=None)
    monkeypatch.setattr(agent, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "call_langchain_groq", groq)
    monkeypatch.setattr(agent, "call_gemini", gemini)

    result = await agent.generate_findings_with_langchain(
        "Fix user validation", "body", "dev", "owner/repo", 42,
        [], FILES, DIFF, 2, 0, with_diagnostics=True,
    )

    assert result.status == "malformed_output"
    assert result.providers_attempted == ["groq", "gemini"]
    assert any("malformed" in warning for warning in result.warnings)


def test_endpoint_marks_provider_failure_without_claiming_clean_pr(monkeypatch):
    generation = agent.FindingGenerationResult(
        findings=[],
        status="provider_failure",
        providers_attempted=["groq", "gemini"],
        warnings=["Groq finding response was unusable or unavailable."],
    )
    _install_endpoint_mocks(monkeypatch, generation)

    response = TestClient(main_module.app).post("/api/analyze-pr", json={"url": PR_URL})
    data = response.json()

    assert response.status_code == 200
    assert data["verificationStatus"] == "no_findings"
    assert "findingGenerationStatus" not in data
    assert any("providers were unavailable" in warning for warning in data["analysisWarnings"])
    assert any("not confirmed clean" in warning for warning in data["analysisWarnings"])
    assert "does not establish that the PR is safe" in data["reviewComment"]
    assert "does not approve the pull request" in data["reviewComment"]


def test_endpoint_marks_successful_zero_findings_separately(monkeypatch):
    generation = agent.FindingGenerationResult(
        findings=[],
        status="zero_findings",
        providers_attempted=["groq"],
        warnings=["Groq completed successfully with zero findings."],
    )
    _install_endpoint_mocks(monkeypatch, generation)

    response = TestClient(main_module.app).post("/api/analyze-pr", json={"url": PR_URL})
    data = response.json()

    assert response.status_code == 200
    assert any("completed successfully with zero findings" in warning for warning in data["analysisWarnings"])
    assert data["reviewComment"]


def test_endpoint_warns_when_generated_findings_cannot_be_verified(monkeypatch):
    generation = agent.FindingGenerationResult(
        findings=[_finding()],
        status="generated",
        providers_attempted=["groq"],
    )
    _install_endpoint_mocks(monkeypatch, generation, with_shas=False)

    response = TestClient(main_module.app).post("/api/analyze-pr", json={"url": PR_URL})
    data = response.json()

    assert response.status_code == 200
    assert data["verificationStatus"] == "skipped"
    assert any("Verification skipped" in warning for warning in data["analysisWarnings"])
    assert not data.get("verifiedFindings")


def test_generic_risks_and_tests_are_not_promoted_without_diff_evidence():
    report = report_service.build_verification_report(
        {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=0,
    )
    context = {
        "title": "Fix user validation",
        "verificationStatus": "no_findings",
        "findingGenerationStatus": "zero_findings",
        "changedFiles": ["src/auth.py"],
        "diffText": DIFF,
        "risks": [{"level": "LOW", "text": "Ensure the full test suite passes before merge."}],
        "testCases": [{"title": "Generic verification", "scenario": "Run the standard checks."}],
    }

    comment = report_service.build_review_comment("LGTM", report, 42, context=context)

    assert "Re-check risk before merge" not in comment
    assert "Run suggested test" not in comment
    assert "absence of findings does not establish that the PR is safe" in comment
    assert "does not approve the pull request" in comment


def test_evidence_grounded_risks_and_tests_are_still_promoted():
    report = report_service.build_verification_report(
        {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=0,
    )
    context = {
        "title": "Fix user validation",
        "verificationStatus": "no_findings",
        "changedFiles": ["src/auth.py"],
        "diffText": DIFF,
        "risks": [{"level": "LOW", "text": "validate_user() changes null handling."}],
        "testCases": [{
            "title": "Null user returns early",
            "scenario": "Call validate_user(None) from src/auth.py.",
        }],
    }

    comment = report_service.build_review_comment("LGTM", report, 42, context=context)

    assert "Re-check risk before merge: `validate_user()` changes null handling." in comment
    assert "Run suggested test: Null user returns early." in comment


def test_provider_tests_without_diff_evidence_are_replaced():
    raw = {
        "summary": ["Adds a null guard."],
        "changeType": "Bug Fix",
        "estimatedReviewTime": "3 min",
        "risks": [],
        "testCases": [{
            "id": "TC-01",
            "title": "Check error handling",
            "scenario": "Make sure the usual error path behaves.",
            "tag": "Unit",
            "expectedOutcome": "No crash.",
        }],
        "reviewComment": "LGTM",
    }

    normalized = ai_service.normalize_ai_output(
        raw=raw,
        title="Fix user validation",
        body="Validate the user before reading id.",
        author="developer",
        repo_name="owner/repo",
        pr_number=42,
        commits=["fix: validate user"],
        files=FILES,
        lines_added=2,
        lines_removed=0,
        diff_text=DIFF,
    )

    titles = [case["title"] for case in normalized["testCases"]]
    assert "Check error handling" not in titles
    assert any(title.startswith("Behavior test for") for title in titles)
    assert all("src/auth.py" in case["scenario"] for case in normalized["testCases"])


def test_no_meaningful_test_is_explicit_when_no_evidence_exists():
    cases = ai_service.build_contextual_test_cases(
        title="No details",
        body="",
        commits=[],
        files=[],
        diff_text="",
        change_type="Enhancement",
    )

    assert len(cases) == 1
    assert cases[0]["title"] == "No meaningful test derived from the supplied diff"


def test_application_source_contains_no_hardcoded_regression_pr_ids():
    app_root = Path(agent.__file__).resolve().parents[1]
    forbidden = re.compile(r"\b(?:16816|15941|1343)\b")

    for source in app_root.rglob("*.py"):
        assert not forbidden.search(source.read_text(encoding="utf-8")), source
