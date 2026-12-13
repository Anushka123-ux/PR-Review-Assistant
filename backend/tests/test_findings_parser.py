"""Regression tests for tolerant, safe structured-findings parsing."""

import logging
from unittest.mock import AsyncMock

import pytest

from app.agents import pr_analysis_agent as agent
from app.agents.pr_analysis_agent import (
    _extract_json,
    _generate_finding_id,
    _parse_findings_from_json,
)
from app.services.llm_runtime import extract_json


def test_parser_accepts_bare_array_and_key_aliases():
    raw = [
        {
            "name": "Null dereference in handler",
            "details": "The handler reads user.id before validating user.",
            "level": "critical",
            "type": "bug",
            "path": "./a/b.py",
            "startLine": 14,
            "endLine": 14,
            "code": "return user.id",
            "recommendation": "Validate user first.",
        }
    ]

    findings = _parse_findings_from_json(raw, ["a/b.py", "README.md"])

    assert len(findings) == 1
    finding = findings[0]
    assert finding.title == "Null dereference in handler"
    assert finding.file_path == "a/b.py"
    assert finding.severity == "CRITICAL"
    assert finding.category == "Bug"
    assert finding.line_start == 14
    assert finding.line_end == 14
    assert finding.suggested_fix == "Validate user first."


def test_parser_resolves_unique_suffix_but_rejects_traversal():
    raw = {
        "issues": [
            {
                "title": "Suffix path",
                "description": "Uses a short unique suffix.",
                "file": "b.py",
            },
            {
                "title": "Traversal attempt",
                "description": "Must be rejected.",
                "file": "../secret.py",
            },
        ]
    }

    findings = _parse_findings_from_json(raw, ["a/b.py", "README.md"])

    assert [f.title for f in findings] == ["Suffix path"]
    assert findings[0].file_path == "a/b.py"


def test_finding_ids_are_stable_when_output_order_changes():
    first = {
        "findings": [
            {"title": "A", "description": "one", "file_path": "a.py"},
            {"title": "B", "description": "two", "file_path": "b.py"},
        ]
    }
    second = {
        "findings": [
            {"title": "B", "description": "two", "file_path": "b.py"},
            {"title": "A", "description": "one", "file_path": "a.py"},
        ]
    }

    ids_first = {f.title: f.finding_id for f in _parse_findings_from_json(first, ["a.py", "b.py"])}
    ids_second = {f.title: f.finding_id for f in _parse_findings_from_json(second, ["a.py", "b.py"])}

    assert ids_first == ids_second
    assert _generate_finding_id("a.py", "A", 0) == ids_first["A"]


def test_extract_json_uses_balanced_scan_not_greedy_regex():
    raw = 'Explanation first. ```json\n{"findings":[{"title":"a } b"}]}\n``` trailing {"broken":'
    parsed = extract_json(raw)

    assert isinstance(parsed, dict)
    assert parsed["findings"][0]["title"] == "a } b"
    assert _extract_json(raw) == parsed


def test_extract_json_and_parser_handle_fenced_top_level_list_and_coercions():
    raw = """Here are the findings:
```JSON
[
  {
    "FilePath": "src/auth.py",
    "Title": "Missing token validation",
    "Issue_Description": "Tokens are accepted without checking expiry.",
    "Severity": "MAJOR",
    "issue_type": "vulnerability",
    "lines": "L14-L18",
    "offending_code": "decode_token(token)",
    "remediation": "Verify exp claim before returning."
  }
]
```"""
    parsed = extract_json(raw)
    assert isinstance(parsed, list)

    findings = _parse_findings_from_json(raw, ["src/auth.py"])
    assert len(findings) == 1
    finding = findings[0]
    assert finding.file_path == "src/auth.py"
    assert finding.title == "Missing token validation"
    assert finding.severity == "HIGH"
    assert finding.category == "Security"
    assert finding.line_start == 14
    assert finding.line_end == 18
    assert finding.code_snippet == "decode_token(token)"
    assert finding.suggested_fix == "Verify exp claim before returning."


@pytest.mark.asyncio
async def test_attempt_findings_provider_logs_first_600_chars_when_zero_parsed(monkeypatch, caplog):
    long_payload = {"unexpected": "x" * 700}
    monkeypatch.setattr(
        agent,
        "_call_finding_provider",
        AsyncMock(return_value=long_payload),
    )

    with caplog.at_level(logging.WARNING, logger="pr-assistant.analysis"):
        attempt = await agent._attempt_findings_provider(
            "gemini", "Gemini", "prompt", ["src/auth.py"]
        )

    assert attempt.findings == []
    assert "Gemini returned 0 valid findings; raw response (first 600 chars):" in caplog.text
    assert "x" * 100 in caplog.text
    assert "x" * 605 not in caplog.text


def test_build_analysis_prompt_formats_cleanly_without_value_error():
    prompt = agent._build_analysis_prompt(
        title="Fix token expiry check",
        body="Ensures expired tokens are rejected.",
        author="developer",
        repo_name="owner/repo",
        pr_number=42,
        commits=["fix: check exp claim"],
        files=[{"filename": "src/auth.py", "status": "modified", "additions": 3, "deletions": 1}],
        diff_text="@@ -10,1 +10,3 @@\n+if expired: raise ValueError('expired')",
        lines_added=3,
        lines_removed=1,
    )

    assert "Repository: owner/repo" in prompt
    assert "PR #42: Fix token expiry check" in prompt
    assert "src/auth.py" in prompt
    assert '{"findings": []}' in prompt
