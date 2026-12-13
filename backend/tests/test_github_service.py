"""GitHub client tests: strict URL validation and bounded pagination."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import HTTPException

from app.services.github_service import (
    _fetch_paginated,
    fetch_pr_details,
    parse_github_pr_url,
)


def test_url_validation_rejects_lookalike_hosts():
    with pytest.raises(HTTPException) as exc:
        parse_github_pr_url("https://github.com.evil.example/owner/repo/pull/1")
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_secondary_failure_is_reported_and_files_are_paginated(monkeypatch):
    class Response:
        def __init__(self, status_code, payload=None):
            self.status_code = status_code
            self.payload = payload if payload is not None else {}
            self.text = str(payload)

        def json(self):
            return self.payload

    def page_number(url):
        return parse_qs(urlsplit(url).query).get("page", [""])[0]

    calls = []
    pr_payload = {
        "title": "Test",
        "user": {"login": "dev"},
        "base": {"sha": "a" * 40},
        "head": {"sha": "b" * 40},
    }
    first_file = {"filename": "a.py", "status": "modified"}
    second_file = {"filename": "b.py", "status": "added"}

    captured_client_kwargs = {}

    class Client:
        def __init__(self, *args, **kwargs):
            captured_client_kwargs.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            calls.append(url)
            if url.endswith("/pulls/1") or "/pulls/1?" in url:
                if "/files" in url or "/commits" in url:
                    pass
                else:
                    return Response(200, pr_payload)
            if "/files" in url and page_number(url) == "1":
                return Response(200, [dict(first_file) for _ in range(100)])
            if "/files" in url and page_number(url) == "2":
                return Response(200, [second_file])
            if "/commits" in url:
                return Response(403, {"message": "API rate limit exceeded"})
            return Response(404, {"message": "unexpected"})

    monkeypatch.setattr(httpx, "AsyncClient", Client)

    result = await fetch_pr_details("owner", "repo", 1)

    assert captured_client_kwargs.get("follow_redirects") is True

    assert result["pr"] == pr_payload
    assert len(result["files"]) == 101
    assert result["commits"] == []
    assert any("Commit history unavailable" in warning for warning in result["warnings"])
    assert len(calls) == 4


@pytest.mark.asyncio
async def test_paginated_fetch_warns_when_page_limit_is_reached():
    class Response:
        status_code = 200

        def json(self):
            return [{"id": index} for index in range(100)]

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            return Response()

    warnings = []

    async with Client() as client:
        items = await _fetch_paginated(
            client,
            "https://api.example.test/items",
            {},
            per_page=100,
            max_pages=3,
            label="Items",
            warnings=warnings,
        )

    assert len(items) == 300
    assert any("capped at 300 items" in warning for warning in warnings)
