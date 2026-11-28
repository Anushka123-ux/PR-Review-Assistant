"""
Tests for FastAPI endpoints: root, health, analyze-pr validation, and backward compatibility.
"""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_root_endpoint():
    """GET / returns 200 and running confirmation."""
    res = client.get("/")
    assert res.status_code == 200
    assert "AI Pull Request Assistant API is running" in res.json().get("message", "")


def test_health_endpoint():
    """GET /health returns version 3.0.0 and health metadata."""
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["version"] == "3.0.0"
    assert "github_token_loaded" in data
    assert "ai_provider" in data
    assert "verification_enabled" in data


def test_invalid_github_urls():
    """POST /api/analyze-pr rejects malformed or non-PR URLs with 400 Bad Request."""
    invalid_urls = [
        "",
        "   ",
        "https://google.com",
        "https://github.com/facebook/react",
        "https://github.com/facebook/react/issues/123",
        "not_a_valid_url",
    ]
    for url in invalid_urls:
        res = client.post("/api/analyze-pr", json={"url": url})
        assert res.status_code == 400
        assert "detail" in res.json()
