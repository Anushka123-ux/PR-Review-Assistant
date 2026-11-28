"""Regression tests for tolerant, safe structured-findings parsing."""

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
