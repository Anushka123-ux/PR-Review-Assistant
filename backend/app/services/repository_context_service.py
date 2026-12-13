"""
Repository Context Service — Lightweight Code Retrieval

This module retrieves relevant code from the repository to provide additional
context for finding verification. It does NOT use embeddings or vector databases.

How it works:
  1. Uses the GitHub REST API to fetch file contents at a specific commit SHA.
  2. For Python files, uses the `ast` module to identify functions, classes, imports.
  3. For other files, uses regex-based text search to find relevant definitions.
  4. Caches retrieved file contents within a single PR analysis to avoid redundant API calls.
  5. Respects retrieval limits (max files, max context size).

The retrieved context is passed to the verification LLM to help determine whether
a finding is real or hallucinated.
"""

import ast
import re
import logging
from typing import Any, Dict, List, Optional, Tuple

import httpx
from app.config import GITHUB_TOKEN

logger = logging.getLogger("pr-assistant.repo-context")

# Limits to avoid excessive API usage
MAX_FILES_PER_FINDING = 5
# Verification reads a compact summary, not whole files. The verification
# prompt applies a further cap, so this bound keeps retrieval and formatting
# predictable without giving up the relevant lines or structure.
MAX_CONTEXT_CHARS = 8000
GITHUB_API_TIMEOUT = 15.0


class RepositoryContextService:
    """
    Retrieves code context from a GitHub repository for finding verification.

    Usage:
        ctx_service = RepositoryContextService(owner, repo, base_sha, head_sha)
        context = await ctx_service.get_context_for_finding(finding, diff_files)
    """

    def __init__(self, owner: str, repo: str, base_sha: str, head_sha: str):
        self.owner = owner
        self.repo = repo
        self.base_sha = base_sha  # PR base (target branch) commit
        self.head_sha = head_sha  # PR head (source branch) commit
        self._file_cache: Dict[str, Optional[str]] = {}  # path -> content (None = not found)

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/vnd.github.v3.raw",
            "User-Agent": "AI-PR-Assistant/2.0",
        }
        if GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
        return headers

    async def _fetch_file_content(self, file_path: str, ref: str) -> Optional[str]:
        """
        Fetch a single file's content from GitHub at a specific commit ref.
        Uses cache to avoid duplicate requests.
        """
        cache_key = f"{file_path}@{ref}"
        if cache_key in self._file_cache:
            return self._file_cache[cache_key]

        url = f"https://api.github.com/repos/{self.owner}/{self.repo}/contents/{file_path}?ref={ref}"

        try:
            async with httpx.AsyncClient(timeout=GITHUB_API_TIMEOUT, follow_redirects=True) as client:
                response = await client.get(url, headers=self._get_headers())
                if response.status_code == 200:
                    content = response.text
                    self._file_cache[cache_key] = content
                    return content
                elif response.status_code == 404:
                    logger.debug(f"File not found: {file_path} at {ref[:8]}")
                    self._file_cache[cache_key] = None
                    return None
                elif response.status_code == 403:
                    logger.warning(f"GitHub API rate limit or access denied for {file_path}")
                    return None
                else:
                    logger.warning(f"GitHub API returned {response.status_code} for {file_path}")
                    return None
        except (httpx.TimeoutException, httpx.RequestError) as e:
            logger.warning(f"Failed to fetch {file_path}: {e}")
            return None

    def _extract_python_context(self, content: str, file_path: str) -> Dict[str, Any]:
        """
        Use Python AST to extract structured info from a Python file:
        - Function definitions (name, line range, decorators)
        - Class definitions (name, line range, methods)
        - Import statements
        """
        context = {
            "functions": [],
            "classes": [],
            "imports": [],
        }

        try:
            tree = ast.parse(content)
        except SyntaxError:
            logger.debug(f"Could not parse {file_path} as Python AST")
            return context

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
                context["functions"].append({
                    "name": node.name,
                    "line_start": node.lineno,
                    "line_end": node.end_lineno or node.lineno,
                    "decorators": [
                        ast.dump(d) if not hasattr(d, 'id') else d.id
                        for d in node.decorator_list
                    ] if node.decorator_list else [],
                })
            elif isinstance(node, ast.ClassDef):
                methods = [
                    m.name for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                context["classes"].append({
                    "name": node.name,
                    "line_start": node.lineno,
                    "line_end": node.end_lineno or node.lineno,
                    "methods": methods,
                })
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    names = [a.name for a in node.names]
                    context["imports"].append(f"from {module} import {', '.join(names)}")
                else:
                    names = [a.name for a in node.names]
                    context["imports"].append(f"import {', '.join(names)}")

        return context

    def _extract_text_context(self, content: str, search_terms: List[str]) -> List[Dict[str, Any]]:
        """
        Lightweight text-based search for relevant code sections.
        Returns matching lines with surrounding context.
        """
        lines = content.split("\n")
        matches = []
        seen_ranges = set()

        for term in search_terms:
            if not term:
                continue
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            for i, line in enumerate(lines):
                if pattern.search(line):
                    # Get surrounding context (5 lines before, 5 after)
                    start = max(0, i - 5)
                    end = min(len(lines), i + 6)
                    range_key = f"{start}-{end}"

                    if range_key not in seen_ranges:
                        seen_ranges.add(range_key)
                        context_lines = lines[start:end]
                        matches.append({
                            "line_start": start + 1,
                            "line_end": end,
                            "snippet": "\n".join(context_lines),
                            "matched_term": term,
                        })

        return matches[:10]  # Limit matches

    def _get_line_range(self, content: str, line_start: Optional[int], line_end: Optional[int]) -> Optional[str]:
        """Get a specific range of lines from file content."""
        if not content or not line_start:
            return None

        lines = content.split("\n")
        total_lines = len(lines)

        start = max(1, line_start) - 1  # Convert to 0-indexed
        end = min(total_lines, line_end or line_start)

        # Include some context around the range
        context_start = max(0, start - 3)
        context_end = min(total_lines, end + 3)

        return "\n".join(lines[context_start:context_end])

    def _find_related_files(
        self,
        file_path: str,
        all_files: List[Dict[str, Any]],
    ) -> List[str]:
        """
        Find files in the PR that might be related to the given file.
        Looks for test files, files in the same directory, and files with similar names.
        """
        related = []
        base_name = file_path.rsplit("/", 1)[-1] if "/" in file_path else file_path
        name_no_ext = base_name.rsplit(".", 1)[0] if "." in base_name else base_name
        dir_path = file_path.rsplit("/", 1)[0] if "/" in file_path else ""

        for f in all_files:
            other_path = f.get("filename", "")
            if other_path == file_path:
                continue

            # Test file for this module
            other_base = other_path.rsplit("/", 1)[-1] if "/" in other_path else other_path
            if f"test_{name_no_ext}" in other_base or f"{name_no_ext}_test" in other_base:
                related.append(other_path)
                continue

            # Same directory
            other_dir = other_path.rsplit("/", 1)[0] if "/" in other_path else ""
            if other_dir == dir_path and other_dir:
                related.append(other_path)
                continue

        return related[:MAX_FILES_PER_FINDING]

    async def get_context_for_finding(
        self,
        finding_file_path: str,
        finding_line_start: Optional[int],
        finding_line_end: Optional[int],
        finding_code_snippet: Optional[str],
        finding_title: str,
        diff_files: List[Dict[str, Any]],
        additional_search_terms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Retrieve relevant repository context for a specific finding.

        Returns a dict with:
          - file_content: full content of the finding's file (head version)
          - base_file_content: content at base ref (for comparison)
          - line_context: specific lines around the finding
          - ast_context: Python AST analysis (if applicable)
          - search_matches: text search results for related terms
          - related_files: content snippets from related files
          - file_exists: whether the file was found
          - total_lines: total number of lines in the file
        """
        context = {
            "file_content": None,
            "base_file_content": None,
            "line_context": None,
            "ast_context": None,
            "search_matches": [],
            "related_files": {},
            "file_exists": False,
            "total_lines": 0,
        }

        # 1. Fetch the finding's file at PR head commit
        head_content = await self._fetch_file_content(finding_file_path, self.head_sha)
        if head_content is not None:
            context["file_exists"] = True
            context["file_content"] = head_content
            context["total_lines"] = len(head_content.split("\n"))

            # Get specific line range context
            if finding_line_start:
                context["line_context"] = self._get_line_range(
                    head_content, finding_line_start, finding_line_end
                )

            # Python AST analysis
            if finding_file_path.endswith(".py"):
                context["ast_context"] = self._extract_python_context(head_content, finding_file_path)

            # Text search for relevant terms
            search_terms = [finding_title]
            if finding_code_snippet:
                # Extract identifiers from the code snippet
                identifiers = re.findall(r'\b[a-zA-Z_]\w+\b', finding_code_snippet)
                search_terms.extend(identifiers[:5])
            if additional_search_terms:
                search_terms.extend(additional_search_terms)

            context["search_matches"] = self._extract_text_context(head_content, search_terms)

        # 2. Fetch base version for comparison
        base_content = await self._fetch_file_content(finding_file_path, self.base_sha)
        if base_content is not None:
            context["base_file_content"] = base_content

        # 3. Find and fetch related files (limited)
        related_paths = self._find_related_files(finding_file_path, diff_files)
        for rel_path in related_paths[:3]:
            rel_content = await self._fetch_file_content(rel_path, self.head_sha)
            if rel_content:
                # Only store first 2000 chars of related files
                context["related_files"][rel_path] = rel_content[:2000]

        return context

    def format_context_for_llm(self, context: Dict[str, Any], file_path: str) -> str:
        """
        Format a compact evidence packet for the verification LLM.

        Relevant lines, file structure and related tests are higher priority
        than a full file dump. When relevant lines are available, the full file
        is intentionally omitted because it duplicates those lines and consumes
        a large share of the provider token budget.
        """
        if not context.get("file_exists"):
            return f"File '{file_path}' was NOT found in the repository at the PR head commit."

        parts: List[str] = []
        char_count = 0

        def append(section: str) -> bool:
            nonlocal char_count
            if char_count >= MAX_CONTEXT_CHARS:
                return False
            remaining = MAX_CONTEXT_CHARS - char_count
            clipped = section[:remaining]
            parts.append(clipped)
            char_count += len(clipped)
            return len(clipped) == len(section)

        append(f"=== File: {file_path} ({context.get('total_lines', '?')} total lines) ===")

        has_line_context = bool(context.get("line_context"))
        if has_line_context:
            append(f"\n--- Relevant Lines ---\n{context['line_context']}")

        ast_ctx = context.get("ast_context") or {}
        if ast_ctx.get("functions"):
            func_list = ", ".join(
                f"{f['name']}() L{f['line_start']}-{f['line_end']}"
                for f in ast_ctx["functions"][:10]
            )
            append(f"\n--- Functions in file ---\n{func_list}")

        if ast_ctx.get("classes"):
            class_list = ", ".join(
                f"{c['name']} L{c['line_start']}-{c['line_end']} "
                f"(methods: {', '.join(c['methods'][:5])})"
                for c in ast_ctx["classes"][:5]
            )
            append(f"\n--- Classes in file ---\n{class_list}")

        if context.get("file_content") and not has_line_context:
            append("\n--- File Content (line reference unavailable) ---")
            append(context["file_content"])

        if context.get("related_files"):
            append("\n--- Related Files ---")
            for rel_path, rel_content in context["related_files"].items():
                append(f"\n[{rel_path}]:\n{rel_content[:1000]}")

        if has_line_context:
            append("\nFull file omitted; relevant lines and structure are provided to stay within the verification budget.")

        return "\n".join(parts)
