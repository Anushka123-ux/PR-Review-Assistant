"""Tests for bounded provider calls, prompt budgets, and honest report status."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from langchain_core.messages import AIMessage

from app.models import Finding, VerificationResult, VerificationStatus
from app.services import ai_service, llm_runtime, report_service, verification_service
from app.services.diff_service import prepare_diff_context
from app.services.report_service import build_verification_report


def test_diff_context_stays_within_character_budget():
    files = [
        {
            "filename": f"file-{index}.py",
            "status": "modified",
            "additions": 100,
            "deletions": 0,
            "patch": "+" + ("x" * 100_000),
        }
        for index in range(5)
    ]

    context = prepare_diff_context(files)

    assert context
    assert len(context) <= llm_runtime.MAX_DIFF_CHARS
    assert "omitted to stay within token budget" in context


@pytest.mark.asyncio
async def test_groq_retries_only_retryable_status(monkeypatch):
    class Response:
        def __init__(self, status_code, payload=None):
            self.status_code = status_code
            self.text = str(payload or "")

        def json(self):
            return {"choices": [{"message": {"content": '{"ok":true}'}}]}

    captured = []
    responses = [Response(429, "rate limited"), Response(200)]

    class Client:
        def __init__(self, *args, **kwargs):
            self.kwargs = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            captured.append(json)
            return responses.pop(0)

    monkeypatch.setattr(llm_runtime, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(llm_runtime, "_backoff", AsyncMock())
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    result = await llm_runtime.call_groq_rest(
        "system", "user", parse_fn=llm_runtime.extract_json
    )

    assert result == {"ok": True}
    assert len(captured) == 2
    assert captured[0]["max_tokens"] == llm_runtime.GROQ_MAX_OUTPUT_TOKENS
    assert captured[0]["max_tokens"] == 3000
    assert captured[0]["reasoning_effort"] == "low"
    assert captured[0]["model"] == llm_runtime.GROQ_MODEL


@pytest.mark.asyncio
async def test_groq_transport_failure_does_not_retry_storm(monkeypatch):
    calls = []

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            calls.append(1)
            raise httpx.TimeoutException("too slow")

    monkeypatch.setattr(llm_runtime, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(llm_runtime, "_backoff", AsyncMock())
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    result = await llm_runtime.call_groq_rest(
        "system", "user", parse_fn=llm_runtime.extract_json
    )

    assert result is None
    assert len(calls) == llm_runtime.LLM_MAX_ATTEMPTS


@pytest.mark.asyncio
async def test_gemini_rest_fallback_runs_after_unusable_sdk_text(monkeypatch):
    class FakeModels:
        def generate_content(self, **kwargs):
            response = MagicMock()
            response.text = "not json"
            return response

    class FakeGenAIClient:
        def __init__(self, *args, **kwargs):
            self.models = FakeModels()

    rest_calls = []

    class Response:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "candidates": [
                    {"content": {"parts": [{"text": '{"verdict":"SUPPORTED"}'}]}}
                ]
            }

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            rest_calls.append((url, json, headers))
            return Response()

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(llm_runtime, "_backoff", AsyncMock())
    monkeypatch.setattr("google.genai.Client", FakeGenAIClient)
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    result = await llm_runtime.call_gemini(
        "system", "user", parse_fn=llm_runtime.extract_json
    )

    assert result == {"verdict": "SUPPORTED"}
    assert len(rest_calls) == 1
    assert "systemInstruction" in rest_calls[0][1]
    assert rest_calls[0][2]["x-goog-api-key"] == "fake-key"


def test_report_status_requires_all_findings_and_no_errors():
    partial = build_verification_report(
        {
            "verified_findings": [{"findingId": "F-1"}],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=2,
    )
    assert partial["verificationStatus"] == "partial"
    assert partial["analysisMode"] == "ai_unverified"

    complete = build_verification_report(
        {
            "verified_findings": [{"findingId": "F-1"}],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )
    assert complete["verificationStatus"] == "complete"
    assert complete["analysisMode"] == "ai_verified"


def test_verification_budget_leaves_room_for_reasoning_tokens():
    # 350 tokens caused empty output; 2048 caused the live Groq 429. 1024 is
    # the bounded budget that keeps reasoning headroom without reserving a
    # large share of the per-minute token limit.
    assert llm_runtime.VERIFICATION_MAX_OUTPUT_TOKENS == 1024


@pytest.mark.asyncio
async def test_langchain_groq_logs_empty_output_finish_reason(monkeypatch, caplog):
    captured = {}

    class FakeChatGroq:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def ainvoke(self, messages):
            return AIMessage(
                content="",
                response_metadata={
                    "finish_reason": "length",
                    "token_usage": {
                        "completion_tokens": 350,
                        "completion_tokens_details": {"reasoning_tokens": 350},
                    },
                },
            )

    monkeypatch.setattr(llm_runtime, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr("langchain_groq.ChatGroq", FakeChatGroq)

    with caplog.at_level(logging.WARNING, logger="pr-assistant.llm"):
        result = await llm_runtime.call_langchain_groq(
            "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=350
        )

    assert result is None
    assert captured["max_tokens"] == 350
    assert "finish_reason=length" in caplog.text
    assert "reasoning_tokens=350" in caplog.text


@pytest.mark.asyncio
async def test_gemini_logs_empty_thinking_output_finish_reason(monkeypatch, caplog):
    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(
                text="",
                candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
                usage_metadata=SimpleNamespace(
                    total_output_tokens=350, thoughts_token_count=350
                ),
            )

    class FakeGenAIClient:
        def __init__(self, *args, **kwargs):
            self.models = FakeModels()

    class Response:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "candidates": [
                    {"content": {"parts": []}, "finishReason": "MAX_TOKENS"}
                ],
                "usageMetadata": {
                    "candidatesTokenCount": 350,
                    "thoughtsTokenCount": 350,
                },
            }

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client", FakeGenAIClient)
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    with caplog.at_level(logging.WARNING, logger="pr-assistant.llm"):
        result = await llm_runtime.call_gemini(
            "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=350
        )

    assert result is None
    assert "MAX_TOKENS" in caplog.text


def test_provider_unavailable_report_is_not_ai_verified():
    report = build_verification_report(
        {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [
                {
                    "findingId": "F-1",
                    "verificationReason": (
                        "Verification LLM unavailable — could not verify this finding."
                    ),
                }
            ],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )

    assert report["verificationStatus"] == "partial"
    assert report["analysisMode"] == "ai_unverified"


def test_review_comment_does_not_approve_uncertain_findings():
    report = build_verification_report(
        {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [
                {
                    "findingId": "F-1",
                    "title": "Unchecked null dereference",
                    "filePath": "src/auth.py",
                    "verificationReason": "Verification LLM unavailable",
                }
            ],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )

    comment = report_service.build_review_comment("LGTM", report, 1343)

    assert "LGTM" not in comment
    assert "does not approve the pull request" in comment
    assert "Unchecked null dereference (src/auth.py)" in comment


@pytest.mark.asyncio
async def test_groq_langchain_honors_retry_after_then_succeeds(monkeypatch):
    attempts = []
    waits = []

    class FakeChatGroq:
        def __init__(self, **kwargs):
            attempts.append(kwargs)

        async def ainvoke(self, messages):
            if len(attempts) == 1:
                raise RuntimeError(
                    "HTTP 429 rate_limit_exceeded: Suggested retry: approximately 9 seconds"
                )
            return AIMessage(content='{"ok":true}')

    monkeypatch.setattr(llm_runtime, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr("langchain_groq.ChatGroq", FakeChatGroq)
    monkeypatch.setattr(
        llm_runtime,
        "_wait_before_retry",
        AsyncMock(side_effect=lambda seconds: waits.append(seconds)),
    )

    result = await llm_runtime.call_langchain_groq(
        "system", "user", parse_fn=llm_runtime.extract_json
    )

    assert result == {"ok": True}
    assert len(attempts) == 2
    assert attempts[0]["max_tokens"] == 3000
    assert attempts[0]["reasoning_effort"] == "low"
    assert waits == [9.0]


@pytest.mark.asyncio
async def test_groq_rate_limit_cannot_succeed_is_bounded(monkeypatch):
    attempts = []
    waits = []

    class FakeChatGroq:
        def __init__(self, **kwargs):
            attempts.append(kwargs)

        async def ainvoke(self, messages):
            raise RuntimeError("HTTP 429 rate limit; retry after 9 seconds")

    monkeypatch.setattr(llm_runtime, "GROQ_API_KEY", "fake-key")
    monkeypatch.setattr("langchain_groq.ChatGroq", FakeChatGroq)
    monkeypatch.setattr(
        llm_runtime,
        "_wait_before_retry",
        AsyncMock(side_effect=lambda seconds: waits.append(seconds)),
    )

    result = await llm_runtime.call_langchain_groq(
        "system", "user", parse_fn=llm_runtime.extract_json
    )

    assert result is None
    assert len(attempts) == llm_runtime.LLM_MAX_ATTEMPTS
    assert len(waits) == 1


@pytest.mark.asyncio
async def test_gemini_sdk_503_then_success(monkeypatch):
    attempts = []
    waits = []

    class FakeModels:
        def generate_content(self, **kwargs):
            attempts.append(kwargs)
            if len(attempts) == 1:
                raise RuntimeError("HTTP 503 temporary high demand")
            return SimpleNamespace(
                text='{"ok":true}', candidates=[], usage_metadata=None
            )

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        llm_runtime,
        "_build_gemini_client",
        lambda: SimpleNamespace(models=FakeModels()),
    )
    monkeypatch.setattr(
        llm_runtime,
        "_wait_before_retry",
        AsyncMock(side_effect=lambda seconds: waits.append(seconds)),
    )

    result = await llm_runtime.call_gemini(
        "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=1024
    )

    assert result == {"ok": True}
    assert len(attempts) == 2
    assert len(waits) == 1


@pytest.mark.asyncio
async def test_gemini_quota_exhausted_429_stops_immediately(monkeypatch):
    rest_calls = []

    class FakeModels:
        def generate_content(self, **kwargs):
            raise RuntimeError(
                "HTTP 429 RESOURCE_EXHAUSTED quota exceeded; retryDelay: 30s"
            )

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            rest_calls.append(1)
            raise AssertionError("quota-exhausted Gemini call must not use REST fallback")

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        llm_runtime,
        "_build_gemini_client",
        lambda: SimpleNamespace(models=FakeModels()),
    )
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    result = await llm_runtime.call_gemini(
        "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=1024
    )

    assert result is None
    assert rest_calls == []


@pytest.mark.asyncio
async def test_gemini_sdk_internal_retries_are_disabled(monkeypatch):
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(
                text='{"ok":true}', candidates=[], usage_metadata=None
            )

    class FakeGenAIClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.models = FakeModels()

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client", FakeGenAIClient)

    result = await llm_runtime.call_gemini(
        "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=1024
    )

    assert result == {"ok": True}
    retry_options = captured["http_options"].retry_options
    assert retry_options.attempts == 1


@pytest.mark.asyncio
async def test_gemini_sdk_passes_generate_content_config_with_json_mime_type(monkeypatch):
    from google.genai import types

    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                text='{"findings":[]}', candidates=[], usage_metadata=None
            )

    monkeypatch.setattr(llm_runtime, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        llm_runtime,
        "_build_gemini_client",
        lambda: SimpleNamespace(models=FakeModels()),
    )

    result = await llm_runtime.call_gemini(
        "system", "user", parse_fn=llm_runtime.extract_json, max_tokens=1200
    )

    assert result == {"findings": []}
    assert isinstance(captured["config"], types.GenerateContentConfig)
    assert captured["config"].response_mime_type == "application/json"
    assert captured["config"].max_output_tokens == 1200


def _verification_finding() -> Finding:
    return Finding(
        findingId="F-1",
        title="Unchecked null dereference",
        description="The handler reads user.id before validation.",
        severity="HIGH",
        category="Bug",
        filePath="src/auth.py",
        lineStart=12,
        suggestedFix="Validate user before reading id.",
    )


def test_verification_prompt_context_is_compact():
    prompt = verification_service._build_verification_prompt(
        _verification_finding(), "x" * 20000
    )

    assert f"truncated to {verification_service.VERIFICATION_CONTEXT_MAX_CHARS} characters" in prompt
    assert len(prompt) < 9000


@pytest.mark.asyncio
async def test_gemini_failure_then_groq_fallback_in_verification(monkeypatch):
    groq_result = VerificationResult(
        findingId="F-1",
        verdict=VerificationStatus.SUPPORTED,
        reasoning="The null guard is missing.",
    )
    gemini_mock = AsyncMock(return_value=None)
    groq_mock = AsyncMock(return_value=groq_result)

    monkeypatch.setattr(verification_service, "_provider_order", lambda: ["gemini", "groq"])
    monkeypatch.setattr(verification_service, "call_gemini", gemini_mock)
    monkeypatch.setattr(verification_service, "call_langchain_groq", groq_mock)

    result = await verification_service.llm_verify_finding(
        _verification_finding(), "if user is None: return None"
    )

    assert result.verdict == VerificationStatus.SUPPORTED
    gemini_mock.assert_awaited_once()
    groq_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_both_providers_unavailable_never_marks_finding_supported(monkeypatch):
    gemini_mock = AsyncMock(return_value=None)
    groq_mock = AsyncMock(return_value=None)

    monkeypatch.setattr(verification_service, "_provider_order", lambda: ["groq", "gemini"])
    monkeypatch.setattr(verification_service, "call_gemini", gemini_mock)
    monkeypatch.setattr(verification_service, "call_langchain_groq", groq_mock)

    result = await verification_service.llm_verify_finding(
        _verification_finding(), "relevant code"
    )

    assert result.verdict == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert result.provider_unavailable is True
    groq_mock.assert_awaited_once()
    gemini_mock.assert_awaited_once()

    uncertain_finding = _verification_finding().model_dump(by_alias=True)
    uncertain_finding["verificationReason"] = result.reasoning
    report = build_verification_report(
        {
            "verified_findings": [],
            "refuted_findings": [],
            "uncertain_findings": [uncertain_finding],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )
    comment = report_service.build_review_comment(
        "VERIFIED", report, 1,
        context={"title": "Fix null handling", "verificationStatus": report["verificationStatus"]},
    )

    assert report["verifiedFindings"] == []
    assert report["verificationStatus"] == "partial"
    assert "VERIFIED" not in comment
    assert "Verification providers were unavailable" in comment


def test_final_review_matches_findings_and_never_approves():
    report = build_verification_report(
        {
            "verified_findings": [
                {
                    "findingId": "F-1",
                    "title": "Unchecked null dereference",
                    "filePath": "src/auth.py",
                    "lineStart": 12,
                    "severity": "HIGH",
                    "suggestedFix": "Validate the user before reading id.",
                }
            ],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )
    context = {
        "title": "Fix null handling",
        "repo": "owner/repo",
        "changeType": "Bug Fix",
        "summary": ["Adds a null guard before the user id is read."],
        "filesChanged": 1,
        "linesAdded": 4,
        "linesRemoved": 1,
        "risks": [{
            "level": "HIGH",
            "text": "Previously dereferenced a null user in validate_user().",
        }],
        "testCases": [{"title": "Null user returns early in validate_user()"}],
        "changedFiles": ["src/auth.py"],
        "diffText": "+def validate_user(user):\n+    return user.id if user else None",
        "analysisWarnings": [],
        "verificationStatus": "complete",
    }

    comment = report_service.build_review_comment(
        "LGTM", report, 1343, context=context
    )

    for heading in (
        "Overall Assessment",
        "Key Observations",
        "Recommendations",
        "Review Outcome",
    ):
        assert heading in comment
    assert "Unchecked null dereference (src/auth.py:12)" in comment
    assert "Validate the user before reading id." in comment
    assert "Previously dereferenced a null user in `validate_user()`." in comment
    assert "Null user returns early" in comment
    assert "LGTM" not in comment
    assert "does not approve the pull request" in comment


def test_partial_report_preserves_completed_findings():
    preserved = {"findingId": "F-1", "title": "Supported issue"}
    report = build_verification_report(
        {
            "verified_findings": [preserved],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 1,
            "error_log": ["Second finding could not be checked"],
        },
        total_initial_findings=2,
    )

    assert report["verifiedFindings"] == [preserved]
    assert report["verificationStatus"] == "partial"
    assert report["analysisMode"] == "ai_unverified"


def test_documentation_change_creates_multiple_contextual_test_cases():
    patch = "+# normalize_class()\n+Call normalize_title() for each documented example.\n"
    files = [{"filename": "docs/api.md", "status": "modified", "patch": patch}]

    cases = ai_service.build_contextual_test_cases(
        title="Document the normalization helpers",
        body="Document how the public normalization helpers behave.",
        commits=["docs: explain normalization"],
        files=files,
        diff_text=patch,
        change_type="Documentation",
    )

    titles = [case["title"] for case in cases]
    assert len(cases) >= 3
    assert "Verify documented behavior against the implementation" in titles
    assert "Check documentation examples against real behavior" in titles
    assert "Validate documented edge cases and defaults" in titles
    assert all("docs/api.md" in case["scenario"] for case in cases)
    assert any("normalize_class()" in case["scenario"] for case in cases)


def test_code_change_creates_behavior_edge_and_regression_tests():
    patch = "+def normalize_class(value):\n+    return normalize_title(value)\n"
    files = [{"filename": "src/utils.py", "status": "modified", "patch": patch}]

    cases = ai_service.build_contextual_test_cases(
        title="Fix normalization of class and title",
        body="Normalize both values before comparison.",
        commits=["fix: normalize values"],
        files=files,
        diff_text=patch,
        change_type="Bug Fix",
    )

    titles = [case["title"] for case in cases]
    assert len(cases) >= 3
    assert any(title.startswith("Behavior test for") for title in titles)
    assert any(title.startswith("Edge-case test for") for title in titles)
    assert any(title.startswith("Regression check for") for title in titles)
    assert any("`normalize_class()`" in title for title in titles)
    assert all("src/utils.py" in case["scenario"] for case in cases)


def test_generic_provider_test_cases_are_replaced_from_diff_context():
    patch = "+# normalize_class()\n+Call normalize_title() in the example.\n"
    files = [{"filename": "docs/api.md", "status": "modified", "patch": patch}]
    raw = {
        "summary": ["Documents the helpers."],
        "changeType": "Documentation",
        "estimatedReviewTime": "3 min",
        "risks": [],
        "testCases": [{
            "id": "TC-01",
            "title": "Core verification for Documentation",
            "scenario": "Verify modified files in PR #1343.",
            "tag": "Unit",
            "expectedOutcome": "Module passes all assertions.",
        }],
        "reviewComment": "LGTM",
    }

    normalized = ai_service.normalize_ai_output(
        raw=raw,
        title="Document the helpers",
        body="Document the helper behavior.",
        author="developer",
        repo_name="owner/repo",
        pr_number=1343,
        commits=["docs: helpers"],
        files=files,
        lines_added=2,
        lines_removed=0,
        diff_text=patch,
    )

    titles = [case["title"] for case in normalized["testCases"]]
    assert "Core verification for Documentation" not in titles
    assert len(titles) >= 3
    assert "Verify documented behavior against the implementation" in titles
    assert "Check documentation examples against real behavior" in titles


def test_pr_1343_recommendation_markdown_uses_inline_code():
    bad_fix = (
        r"Replace *normalize\_class()* and *normalize\_title()* "
        r"with normalize_class() and normalize_title()."
    )
    report = build_verification_report(
        {
            "verified_findings": [{
                "findingId": "F-1343-1",
                "title": "Inconsistent helper names",
                "filePath": "README.md",
                "severity": "LOW",
                "suggestedFix": bad_fix,
            }],
            "refuted_findings": [],
            "uncertain_findings": [],
            "retried_count": 0,
            "error_log": [],
        },
        total_initial_findings=1,
    )
    context = {
        "title": "Document normalize helpers",
        "repo": "owner/repo",
        "changeType": "Documentation",
        "summary": ["Clarifies helper behavior."],
        "filesChanged": 1,
        "linesAdded": 4,
        "linesRemoved": 0,
        "risks": [],
        "testCases": [{"title": r"Verify *normalize\_class()* behavior"}],
        "analysisWarnings": [],
        "verificationStatus": "complete",
    }

    comment = report_service.build_review_comment(
        "LGTM", report, 1343, context=context
    )

    assert "Replace `normalize_class()` and `normalize_title()`" in comment
    assert "with `normalize_class()` and `normalize_title()`." in comment
    assert r"normalize\_class" not in comment
    assert r"normalize\_title" not in comment
    assert "*normalize_class()" not in comment
    assert "*normalize_title()" not in comment
    assert comment.count("`normalize_class()`") >= 2
    assert comment.count("`normalize_title()`") >= 2
    assert "LGTM" not in comment
    assert "does not approve the pull request" in comment
