import sys
from pathlib import Path

# Ensure backend root is always in sys.path
backend_root = Path(__file__).resolve().parent.parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from fastapi import HTTPException
from app.config import GITHUB_TOKEN, redact_secrets


def parse_github_pr_url(url: str) -> Tuple[str, str, int]:
    """
    Extracts owner, repo, and pull_number from a GitHub PR URL.
    Handles various formats:
    - https://github.com/owner/repo/pull/123
    - https://github.com/owner/repo/pull/123/files
    - github.com/owner/repo/pull/123
    - https://github.com/owner/repo/pull/123?tab=commits#issuecomment-123
    """
    cleaned_url = url.strip()
    pattern = (
        r"^(?:https?://)?(?:www\.)?github\.com/"
        r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)"
        r"(?:/[^\s?#]*)?(?:\?[^\s#]*)?(?:#\S*)?$"
    )
    match = re.match(pattern, cleaned_url, re.IGNORECASE)
    if not match:
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub Pull Request URL. Expected format: https://github.com/owner/repo/pull/123",
        )
    owner, repo, pr_number = match.groups()
    return owner, repo, int(pr_number)


def get_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "AI-PR-Assistant/2.0",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


async def _fetch_paginated(
    client: httpx.AsyncClient,
    url: str,
    headers: Dict[str, str],
    per_page: int,
    max_pages: int,
    label: str,
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """Fetch a bounded number of pages so large PRs are not silently truncated."""
    items: List[Dict[str, Any]] = []
    separator = "&" if "?" in url else "?"

    for page in range(1, max_pages + 1):
        response = await client.get(
            f"{url}{separator}per_page={per_page}&page={page}", headers=headers
        )
        if response.status_code != 200:
            warnings.append(
                f"{label} unavailable on page {page} (GitHub status {response.status_code}); analysis may be incomplete."
            )
            break

        batch = response.json()
        if not isinstance(batch, list):
            warnings.append(f"{label} returned an unexpected payload; analysis may be incomplete.")
            break

        items.extend(item for item in batch if isinstance(item, dict))
        if len(batch) < per_page:
            break
        if page == max_pages:
            warnings.append(
                f"{label} was capped at {max_pages * per_page} items to keep the analysis bounded."
            )

    return items


async def fetch_pr_details(owner: str, repo: str, pull_number: int) -> Dict[str, Any]:
    """
    Fetches PR details, changed files, and commits from the GitHub REST API.
    Handles error states, rate limiting, redirects, and private repositories.
    """
    headers = get_headers()
    base_url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}"
    warnings: List[str] = []

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=False) as client:
            # 1. Fetch main PR object
            pr_response = await client.get(base_url, headers=headers)
            if pr_response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail=f"Pull request not found for {owner}/{repo}#{pull_number}. Check if the repository is private or misspelled.",
                )
            elif pr_response.status_code == 401:
                raise HTTPException(
                    status_code=401,
                    detail="GitHub authentication failed. Your GITHUB_TOKEN in backend/.env may be invalid or expired.",
                )
            elif pr_response.status_code == 403:
                data = pr_response.json() if pr_response.headers.get("content-type", "").startswith("application/json") else {}
                detail_msg = redact_secrets(
                    data.get("message", "GitHub API rate limit exceeded.")
                )
                raise HTTPException(
                    status_code=403,
                    detail=f"{detail_msg} Please configure a valid GITHUB_TOKEN in backend/.env to increase rate limits.",
                )
            elif pr_response.status_code != 200:
                raise HTTPException(
                    status_code=pr_response.status_code,
                    detail=(
                        f"GitHub API returned error ({pr_response.status_code}): "
                        f"{redact_secrets(pr_response.text)[:200]}"
                    ),
                )

            pr_data = pr_response.json()

            # 2. Fetch changed files and patches (bounded pagination)
            files_data = await _fetch_paginated(
                client,
                f"{base_url}/files",
                headers,
                per_page=100,
                max_pages=3,
                label="Changed file list",
                warnings=warnings,
            )

            # 3. Fetch commits (bounded pagination)
            commits_data = await _fetch_paginated(
                client,
                f"{base_url}/commits",
                headers,
                per_page=50,
                max_pages=3,
                label="Commit history",
                warnings=warnings,
            )

            commit_messages = [
                c.get("commit", {}).get("message", "").strip()
                for c in commits_data
                if c.get("commit", {}).get("message")
            ]

            return {
                "pr": pr_data,
                "files": files_data,
                "commits": commit_messages,
                "warnings": warnings,
            }
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Timeout while connecting to GitHub API. Please check your internet connection and try again.",
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=502,
            detail=f"Network error while connecting to GitHub API: {redact_secrets(str(e))}",
        )
