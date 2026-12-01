"""
Tests for AI model configuration, secret redaction, fallback order, and
zero-finding / heuristic verification status reporting.
"""

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app import config
from app.services import ai_service, llm_runtime
from app.services.report_service import build_verification_report


def test_configured_model_names():
    """Verify retired models were replaced with the required supported models."""
    assert config.GROQ_MODEL == "openai/gpt-oss-120b"
    assert config.GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_redact_secrets_masks_configured_keys(monkeypatch):
    """Ensure redact_secrets strips any configured API keys from strings."""
    monkeypatch.setattr(config, "GEMINI_API_KEY", "AIza_dummy_secret_key_12345")
    monkeypatch.setattr(config, "GROQ_API_KEY", "gsk_dummy_secret_key_67890")
    monkeypatch.setattr(config, "GITHUB_TOKEN", "ghp_dummy_secret_token_abcde")

    raw = "Error calling url?key=AIza_dummy_secret_key_12345 with gsk_dummy_secret_key_67890 and ghp_dummy_secret_token_abcde"
    cleaned = config.redact_secrets(raw)

    assert "AIza_dummy_secret_key_12345" not in cleaned
    assert "gsk_dummy_secret_key_67890" not in cleaned
    assert "ghp_dummy_secret_token_abcde" not in cleaned
    assert "***REDACTED***" in cleaned


@pytest.mark.asyncio
async def test_gemini_rest_uses_header_not_query_param(monkeypatch):
    """Ensure Gemini REST fallback sends x-goog-api-key header and never puts key in URL."""
    monkeypatch.setattr(ai_service, "GEMINI_API_KEY", "test-gemini-secret-key")
    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "test-gemini-secret-key")

    captured = {}

    class FakeResponse:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"summary":["Ok"],"changeType":"Bug Fix","estimatedReviewTime":"3 min","risks":[],"testCases":[],"reviewComment":"LGTM"}'
                                }
                            ]
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["headers"] = headers or {}
            captured["json"] = json
            return FakeResponse()

    # Force SDK to fail so REST fallback executes
    with patch("google.genai.Client", side_effect=RuntimeError("SDK unavailable")), patch(
        "httpx.AsyncClient", FakeAsyncClient
    ):
        result = await ai_service.generate_gemini_analysis("test prompt")

    assert result is not None
    assert "test-gemini-secret-key" not in captured["url"]
    assert "?key=" not in captured["url"]
    assert config.GEMINI_MODEL in captured["url"]
    assert captured["headers"].get("x-goog-api-key") == "test-gemini-secret-key"


@pytest.mark.asyncio
async def test_fallback_order_groq_to_gemini_to_heuristic(monkeypatch):
    """Verify fallback order: Groq -> Gemini -> Heuristic."""
    monkeypatch.setattr(ai_service, "GROQ_API_KEY", "fake-groq")
    monkeypatch.setattr(ai_service, "GEMINI_API_KEY", "fake-gemini")

    call_order = []

    async def mock_groq(prompt):
        call_order.append("groq")
        return None  # Simulate Groq failure

    async def mock_gemini(prompt):
        call_order.append("gemini")
        return {
            "summary": ["Gemini summary"],
            "changeType": "Feature",
            "estimatedReviewTime": "5 min",
            "risks": [],
            "testCases": [],
            "reviewComment": "Gemini review",
        }

    monkeypatch.setattr(ai_service, "generate_groq_analysis", mock_groq)
    monkeypatch.setattr(ai_service, "generate_gemini_analysis", mock_gemini)

    res = await ai_service.analyze_pr_with_ai(
        title="Add feature",
        body="Body",
        author="dev",
        repo_name="owner/repo",
        pr_number=1,
        commits=["feat: add x"],
        files=[{"filename": "a.py", "status": "modified", "additions": 1, "deletions": 0}],
        diff_text="+x = 1",
        lines_added=1,
        lines_removed=0,
    )
    assert call_order == ["groq", "gemini"]
    assert res["provider"] == "gemini"

    # Now simulate both Groq and Gemini failing -> heuristic fallback
    call_order.clear()

    async def mock_gemini_fail(prompt):
        call_order.append("gemini")
        return None

    monkeypatch.setattr(ai_service, "generate_gemini_analysis", mock_gemini_fail)

    res_heuristic = await ai_service.analyze_pr_with_ai(
        title="Add feature",
        body="Body",
        author="dev",
        repo_name="owner/repo",
        pr_number=1,
        commits=["feat: add x"],
        files=[{"filename": "a.py", "status": "modified", "additions": 1, "deletions": 0}],
        diff_text="+x = 1",
        lines_added=1,
        lines_removed=0,
    )
    assert call_order == ["groq", "gemini"]
    assert res_heuristic["provider"] == "heuristic"


def test_report_service_does_not_claim_verified_when_zero_findings():
    """Ensure zero initial findings never claims ai_verified or complete."""
    report = build_verification_report(
        workflow_result={
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=0,
    )
    assert report["analysisMode"] == "ai_unverified"
    assert report["verificationStatus"] == "no_findings"
