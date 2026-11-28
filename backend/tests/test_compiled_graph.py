"""Execute the real compiled LangGraph with mocked external calls."""

from unittest.mock import MagicMock

import pytest

from app.graph import workflow as workflow_module
from app.models import Finding


def make_finding(finding_id="F-1", title="Example issue"):
    return Finding(
        findingId=finding_id,
        title=title,
        description="A concrete issue in a changed file.",
        severity="HIGH",
        category="Bug",
        filePath="src/example.py",
    )


def install_context_stubs(monkeypatch):
    """Replace only external retrieval / LLM calls; keep real graph routing."""
    monkeypatch.setattr(
        workflow_module, "RepositoryContextService", MagicMock(name="ContextService")
    )

    async def fake_retrieve(state):
        return {
            "current_context": {"file_exists": True},
            "current_context_text": "def example():\n    return 1",
            "retrieval_failed": False,
            "retrieval_error": None,
        }

    def fake_hard(state):
        return {
            "hard_verification_passed": True,
            "hard_verification_reason": "File and snippet match",
            "retrieval_failed": False,
        }

    monkeypatch.setattr(workflow_module, "retrieve_context", fake_retrieve)
    monkeypatch.setattr(workflow_module, "hard_verify_node", fake_hard)
    return fake_retrieve, fake_hard


@pytest.mark.asyncio
async def test_compiled_graph_supported_path_reuses_context_service(monkeypatch):
    install_context_stubs(monkeypatch)
    seen_services = []

    original_retrieve = workflow_module.retrieve_context

    async def fake_retrieve(state):
        seen_services.append(state.get("context_service"))
        return await original_retrieve(state)

    monkeypatch.setattr(workflow_module, "retrieve_context", fake_retrieve)

    async def fake_llm(state):
        return {
            "llm_verdict": {
                "findingId": state["current_finding"]["findingId"],
                "verdict": "SUPPORTED",
                "reasoning": "Code confirms the issue.",
                "providerUnavailable": False,
            }
        }

    monkeypatch.setattr(workflow_module, "llm_verify_node", fake_llm)

    result = await workflow_module.run_verification_workflow(
        owner="owner",
        repo="repo",
        base_sha="a" * 40,
        head_sha="b" * 40,
        pr_metadata={},
        diff_files=[{"filename": "src/example.py", "patch": "+return 1"}],
        diff_text="+return 1",
        initial_findings=[make_finding()],
    )

    assert len(result["verified_findings"]) == 1
    assert result["verified_findings"][0]["verificationStatus"] == "SUPPORTED"
    assert len(seen_services) == 1
    assert result["error_log"] == []


@pytest.mark.asyncio
async def test_compiled_graph_retry_clears_stale_verdict(monkeypatch):
    install_context_stubs(monkeypatch)
    calls = []

    async def fake_llm(state):
        retry_count = state.get("retry_count", 0)
        calls.append(retry_count)
        if retry_count == 0:
            return {
                "llm_verdict": {
                    "verdict": "INSUFFICIENT_EVIDENCE",
                    "reasoning": "STALE",
                    "missingContext": "Caller of example() is needed",
                }
            }
        assert state.get("llm_verdict") is None
        return {
            "llm_verdict": {
                "verdict": "SUPPORTED",
                "reasoning": "FRESH",
            }
        }

    monkeypatch.setattr(workflow_module, "llm_verify_node", fake_llm)

    result = await workflow_module.run_verification_workflow(
        owner="owner",
        repo="repo",
        base_sha="a" * 40,
        head_sha="b" * 40,
        pr_metadata={},
        diff_files=[],
        diff_text="",
        initial_findings=[make_finding()],
    )

    assert calls == [0, 1]
    assert result["retried_count"] == 1
    assert len(result["verified_findings"]) == 1
    assert result["verified_findings"][0]["verificationReason"] == "FRESH"
    assert "STALE" not in result["verified_findings"][0]["verificationReason"]


@pytest.mark.asyncio
async def test_compiled_graph_retrieval_failure_is_uncertain_not_refuted(monkeypatch):
    install_context_stubs(monkeypatch)
    monkeypatch.setattr(
        workflow_module,
        "retrieve_context",
        lambda state: {
            "current_context": {"retrieval_failed": True},
            "current_context_text": "Repository context unavailable.",
            "retrieval_failed": True,
            "retrieval_error": "GitHub 503",
        },
    )
    monkeypatch.setattr(
        workflow_module,
        "hard_verify_node",
        lambda state: {
            "hard_verification_passed": False,
            "hard_verification_reason": "CONTEXT_RETRIEVAL_FAILED",
            "retrieval_failed": True,
            "retrieval_error": "GitHub 503",
        },
    )
    llm_calls = []

    async def fake_llm(state):
        llm_calls.append(1)
        return {"llm_verdict": {"verdict": "SUPPORTED"}}

    monkeypatch.setattr(workflow_module, "llm_verify_node", fake_llm)

    result = await workflow_module.run_verification_workflow(
        owner="owner",
        repo="repo",
        base_sha="a" * 40,
        head_sha="b" * 40,
        pr_metadata={},
        diff_files=[],
        diff_text="",
        initial_findings=[make_finding()],
    )

    assert llm_calls == []
    assert result["refuted_findings"] == []
    assert len(result["uncertain_findings"]) == 1
    assert "GitHub 503" in result["uncertain_findings"][0]["verificationReason"]


@pytest.mark.asyncio
async def test_compiled_graph_provider_unavailable_does_not_retry(monkeypatch):
    install_context_stubs(monkeypatch)
    calls = []

    async def fake_llm(state):
        calls.append(1)
        return {
            "llm_verdict": {
                "verdict": "INSUFFICIENT_EVIDENCE",
                "reasoning": "LLM provider unavailable",
                "providerUnavailable": True,
            }
        }

    monkeypatch.setattr(workflow_module, "llm_verify_node", fake_llm)

    result = await workflow_module.run_verification_workflow(
        owner="owner",
        repo="repo",
        base_sha="a" * 40,
        head_sha="b" * 40,
        pr_metadata={},
        diff_files=[],
        diff_text="",
        initial_findings=[make_finding()],
    )

    assert len(calls) == 1
    assert len(result["uncertain_findings"]) == 1
    assert result["retried_count"] == 0


@pytest.mark.asyncio
async def test_compiled_graph_crash_preserves_partial_results_and_redacts(monkeypatch):
    install_context_stubs(monkeypatch)
    calls = []

    async def fake_llm(state):
        calls.append(1)
        if len(calls) == 1:
            return {
                "llm_verdict": {
                    "verdict": "SUPPORTED",
                    "reasoning": "First finding confirmed.",
                }
            }
        raise RuntimeError("provider key gsk_123456789012345678 should be hidden")

    monkeypatch.setattr(workflow_module, "llm_verify_node", fake_llm)

    result = await workflow_module.run_verification_workflow(
        owner="owner",
        repo="repo",
        base_sha="a" * 40,
        head_sha="b" * 40,
        pr_metadata={},
        diff_files=[],
        diff_text="",
        initial_findings=[
            make_finding("F-1", "First"),
            make_finding("F-2", "Second"),
        ],
    )

    assert len(result["verified_findings"]) == 1
    assert len(result["uncertain_findings"]) == 1
    assert result["error_log"]
    assert "gsk_123456789012345678" not in str(result["error_log"])
