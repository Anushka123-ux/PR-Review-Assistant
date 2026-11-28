"""
Tests for Hard Verification and LLM Verification logic.
"""

import pytest
from app.models import Finding, FindingSeverity, FindingCategory, VerificationStatus
from app.services.verification_service import hard_verify_finding, _parse_verification_response


def test_hard_verify_existing_file_and_valid_lines():
    """Hard verification succeeds when file exists and line range is within file bounds."""
    finding = Finding(
        findingId="F-TEST-1",
        title="Division by zero",
        description="y can be 0",
        severity=FindingSeverity.HIGH,
        category=FindingCategory.BUG,
        filePath="src/calculator.py",
        lineStart=5,
        lineEnd=7,
        codeSnippet="return x / y",
    )
    repo_context = {
        "file_exists": True,
        "total_lines": 20,
        "file_content": "def divide(x, y):\n    # Divide x by y\n    if True:\n        print('calc')\n        return x / y\n",
    }
    diff_files = [{"filename": "src/calculator.py", "patch": "@@ -5,3 +5,3 @@\n+ return x / y"}]

    res = hard_verify_finding(finding, repo_context, diff_files)
    assert res.passed is True
    assert "passed" in res.reason.lower()


def test_hard_verify_rejects_nonexistent_file():
    """Hard verification rejects findings referencing a file not in repo or PR."""
    finding = Finding(
        findingId="F-TEST-2",
        title="Security leak",
        description="Bad token handling",
        severity=FindingSeverity.CRITICAL,
        category=FindingCategory.SECURITY,
        filePath="nonexistent/secrets.py",
        lineStart=1,
    )
    repo_context = {
        "file_exists": False,
        "total_lines": 0,
        "file_content": None,
    }
    diff_files = [{"filename": "src/main.py", "patch": ""}]

    res = hard_verify_finding(finding, repo_context, diff_files)
    assert res.passed is False
    assert "File does not exist" in res.reason


def test_hard_verify_rejects_invalid_line_numbers():
    """Hard verification rejects line numbers exceeding total lines in source file."""
    finding = Finding(
        findingId="F-TEST-3",
        title="Syntax error",
        description="Broken syntax at end of file",
        severity=FindingSeverity.MEDIUM,
        category=FindingCategory.BUG,
        filePath="src/small.py",
        lineStart=150,  # File only has 10 lines
        lineEnd=155,
    )
    repo_context = {
        "file_exists": True,
        "total_lines": 10,
        "file_content": "\n".join([f"line {i}" for i in range(10)]),
    }
    diff_files = [{"filename": "src/small.py", "patch": ""}]

    res = hard_verify_finding(finding, repo_context, diff_files)
    assert res.passed is False
    assert "Invalid line number" in res.reason


def test_hard_verify_rejects_fabricated_snippet():
    """Hard verification rejects findings with completely fabricated code snippets."""
    finding = Finding(
        findingId="F-TEST-4",
        title="Fabricated issue",
        description="Fabricated vulnerability",
        severity=FindingSeverity.CRITICAL,
        category=FindingCategory.SECURITY,
        filePath="src/clean.py",
        lineStart=1,
        codeSnippet="completely_hallucinated_function_call_that_does_not_exist_at_all(9999999)",
    )
    repo_context = {
        "file_exists": True,
        "total_lines": 5,
        "file_content": "def hello():\n    print('world')\n    return True\n",
    }
    diff_files = [{"filename": "src/clean.py", "patch": "@@ -1,3 +1,3 @@"}]

    res = hard_verify_finding(finding, repo_context, diff_files)
    assert res.passed is False
    assert "Code snippet does not match source" in res.reason


def test_parse_llm_verification_supported():
    """Test parsing LLM response for SUPPORTED verdict."""
    raw_llm = """```json
    {
      "verdict": "SUPPORTED",
      "reasoning": "The division by y without zero-check is confirmed on line 5.",
      "evidence": "return x / y",
      "confidence": 0.95
    }
    ```"""
    result = _parse_verification_response(raw_llm, "F-100")
    assert result is not None
    assert result.verdict == VerificationStatus.SUPPORTED
    assert result.confidence == 0.95


def test_parse_llm_verification_refuted():
    """Test parsing LLM response for REFUTED verdict."""
    raw_llm = """{
      "verdict": "REFUTED",
      "reasoning": "y is already checked for zero on line 4 with if y == 0: raise ValueError.",
      "confidence": 0.98
    }"""
    result = _parse_verification_response(raw_llm, "F-101")
    assert result is not None
    assert result.verdict == VerificationStatus.REFUTED


def test_parse_llm_verification_insufficient_evidence():
    """Test parsing LLM response for INSUFFICIENT_EVIDENCE verdict with missing context."""
    raw_llm = """{
      "verdict": "INSUFFICIENT_EVIDENCE",
      "reasoning": "Cannot determine if session is authenticated without seeing auth middleware.",
      "missing_context": "Need auth middleware definition in src/middleware/auth.py",
      "confidence": 0.5
    }"""
    result = _parse_verification_response(raw_llm, "F-102")
    assert result is not None
    assert result.verdict == VerificationStatus.INSUFFICIENT_EVIDENCE
    assert "middleware" in result.missing_context
