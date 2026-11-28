# ReviewPulse AI — Phase 4 Provider Reliability & Review Quality Fix Report

## 1. Scope and safety

- Source: only the latest delivered ZIP (`ai-pr-assistant-phase3-fixed.zip`) was extracted and used.
- Working copy: `.work/phase4/reviewpulse-provider-fixes/`.
- The original ZIP, the Phase 1 audit copy, the Phase 3 ZIP, and all previously delivered ZIPs were left untouched.
- Architecture preserved: React + Vite, FastAPI, LangChain + LangGraph `StateGraph`, Groq/Gemini integration, and GitHub REST retrieval.
- No vector database, embeddings, microservice, redesign, or unrelated dependency was added.
- Configured models were preserved: `GROQ_MODEL = "openai/gpt-oss-120b"` and `GEMINI_MODEL = "gemini-3.8-flash"`.
- No real Groq or Gemini API call was made during this phase. No credentials were requested, printed, or committed.
- `backend/test_integration.py` is network-dependent and does call public GitHub PR URLs; it passed without credentials. All provider/retry/graph behavior was validated with mocks.

## 2. Deliverable

- New ZIP: `ai-pr-assistant-phase4-provider-fixes.zip` in the workspace root.
- It contains source, tests, `README.md`, this report, and blank `.env.example` files.
- It excludes `.env`, secrets, `.venv`, `venv`, `node_modules`, `dist`, `.git`, `__pycache__`, `.pytest_cache`, `*.pyc`, `desktop.ini`, `Thumbs.db`, `.DS_Store`, logs, and temporary files.
- Existing ZIPs were not overwritten.

## 3. Root causes confirmed

### 3.1 Groq `HTTP 429 TPM limit exceeded`

Live error data:

```text
Limit: 8000 TPM
Used: 6327
Requested: 2881
Suggested retry: approximately 9 seconds
```

Cause:

- Verification reserved `max_tokens=2048`. Prompt tokens were about `2881 - 2048 = 833`; adding this to `Used: 6327` produced the reported `Requested: 2881` and exceeded the 8,000 TPM limit.
- The old REST retry path made 2 quick attempts with `0.5s` and `1.0s` backoff and ignored the suggested approximately 9-second wait.
- The verification prompt carried up to 12,000 characters of evidence, while repository retrieval allowed up to 30,000 characters. Relevant lines were duplicated by a full-file dump, inflating prompt tokens.

### 3.2 Gemini `HTTP 503 temporary high demand`

Cause:

- The SDK client had no application retry configuration, so SDK-internal retries (up to 5 attempts) could run inside `asyncio.to_thread`.
- `asyncio.wait_for` over that thread did not reliably stop background SDK retries after a timeout, creating retry storms.

### 3.3 Gemini REST `HTTP 429 quota exceeded`

Cause:

- All `429` responses were treated identically as retryable.
- `error.details[].retryDelay` was ignored.
- A temporary rate limit and an exhausted daily/monthly quota were indistinguishable, so exhausted quota still triggered retries and unnecessary REST fallback.

### 3.4 Review quality and report contract

Cause:

- `build_review_comment` only replaced generated review text when `uncertainCount > 0`. Reports with no uncertain findings could pass through generic text or `"LGTM"`.
- The normalization fallback also contained hard-coded `"LGTM"`.
- The dashboard rendered nine top-level blocks, used `reviewpulse[bot] / automated PR review`, and did not have a dedicated `AI Pull Request Review` section.
- `Post to GitHub` was disabled but labeled `Soon`, implying a planned capability that is not implemented.

## 4. Exact files and functions modified

### Backend

| File | Functions / symbols changed |
| --- | --- |
| `backend/app/services/llm_runtime.py` | Constants: `LLM_TIMEOUT_SECONDS`, `LLM_MAX_ATTEMPTS`, `GEMINI_SDK_MAX_ATTEMPTS`, `MAX_RATE_LIMIT_WAIT_SECONDS`, `VERIFICATION_MAX_OUTPUT_TOKENS`, `MAX_ANALYSIS_DIFF_CHARS`, `MAX_CONTEXT_CHARS`. Helpers: `_backoff`, `_wait_before_retry`, `_parse_delay_seconds`, `_response_text`, `_response_retry_delay`, `_exception_retry_delay`, `_is_exhausted_quota`, `_http_status`, `_wait_for_rate_limit`. Calls: `call_groq_rest`, `call_langchain_groq`, `_build_gemini_client`, `call_gemini`. |
| `backend/app/services/verification_service.py` | New compact-prompt constants; `_build_verification_prompt`; new `_provider_order`; new `_call_verification_provider`; `llm_verify_finding`. |
| `backend/app/services/repository_context_service.py` | `MAX_CONTEXT_CHARS`; `format_context_for_llm`. |
| `backend/app/services/ai_service.py` | Import of bounded budgets; `SYSTEM_PROMPT`; `generate_heuristic_analysis` review text; `normalize_ai_output` fallback review; `analyze_pr_with_ai` diff budget. |
| `backend/app/agents/pr_analysis_agent.py` | `_build_analysis_prompt` now uses `MAX_ANALYSIS_DIFF_CHARS`. |
| `backend/app/services/report_service.py` | `build_review_comment` rebuilt; `build_verification_report` status handling; helpers `_as_count`, `_has_provider_unavailable`, `_text`, `_as_list`, `_finding_label`. |
| `backend/app/main.py` | `analyze_pr_endpoint` builds `review_context` and always passes it to `build_review_comment`. |
| `backend/tests/test_provider_limits.py` | Added provider/retry/budget/report regressions. |
| `backend/tests/test_mocked_analysis_flow.py` | Updated mocked generated text to `"LGTM"` and added no-approval/consistency assertions. |

### Frontend

| File | Change |
| --- | --- |
| `frontend/src/pages/ReportPage.jsx` | Rebuilt into exactly eight ordered `ReportSection` blocks; changed files nested under Affected Modules; findings nested under Code Review Findings; verification compacted; final `AI Pull Request Review` section added. |
| `frontend/src/components/SummaryCard.jsx` | Added `embedded` mode so it nests inside Summary. |
| `frontend/src/components/AffectedModulesChart.jsx` | Added `embedded` mode and an empty state. |
| `frontend/src/components/ChangedFilesCard.jsx` | Added `embedded` mode, nested heading, and empty state. |
| `frontend/src/components/VerifiedFindingsCard.jsx` | Added `embedded` mode and `Supported Findings` nested heading. |
| `frontend/src/components/UncertainFindingsCard.jsx` | Added `embedded` mode and nested heading. |
| `frontend/src/components/RisksCard.jsx` | Added `embedded` mode. |
| `frontend/src/components/TestCasesCard.jsx` | Added `embedded` mode. |
| `frontend/src/components/VerificationSummaryCard.jsx` | Replaced large status card with compact three-metric strip; removed stale props. |
| `frontend/src/components/ReviewCommentCard.jsx` | Replaced bot identity with `AI Pull Request Review`; corrected footer; made `Post to GitHub` honestly disabled (`Unavailable`); added `embedded` mode. |
| `frontend/src/pages/DocsPage.jsx` | Corrected review-synthesis wording; no claim of direct GitHub posting. |
| `frontend/package.json` | Added `npm test` script. |
| `frontend/src/services/reportSections.test.mjs` | New source-contract test for section order and review-card wording. |
| `README.md` | Updated budgets, retry behavior, report structure, tests, and limitations. |

## 5. Before / after token budgets

| Budget | Before (Phase 3) | After (Phase 4) | Reason |
| --- | ---: | ---: | --- |
| `VERIFICATION_MAX_OUTPUT_TOKENS` | 2048 | **1024** | Halves reserved TPM while keeping reasoning headroom above the old 350-token empty-output failure. |
| Verification prompt evidence cap | 12,000 chars | **6,000 chars** | Keeps only enough source evidence for a verdict. |
| Retrieved repository context cap | 30,000 chars | **8,000 chars** | Prevents whole-file dumps from flowing into verification. |
| Findings-analysis diff cap | 18,000 chars | **12,000 chars** | Reduces initial-analysis prompt size. |
| General-analysis diff cap | up to 18,000 chars | **12,000 chars** | Explicit shared cap via `MAX_ANALYSIS_DIFF_CHARS`. |

Effective requested-token reduction for the reported live case: the verification reservation drops from 2048 to 1024 tokens, and the evidence prompt is roughly halved, so `Requested: 2881` should fall to roughly 1600–1800 tokens depending on the finding. This is an estimate; no live provider call was made to re-measure it.

`format_context_for_llm` now appends relevant lines, file structure, and related files within one global 8,000-character bound. When relevant lines are available, the full-file dump is omitted instead of duplicating the same source. Every section is clipped by one `char_count` accumulator, so AST and related-file sections can no longer exceed the advertised budget.

## 6. Retry and fallback behavior after the fix

- SDK retries are disabled: Gemini `HttpOptions` uses `HttpRetryOptions(attempts=1)` and an explicit 12-second timeout. Application-level attempts are the only retries.
- Groq REST/LangChain and Gemini SDK/REST use at most 2 attempts each.
- `Retry-After` headers and textual `retryDelay` / `approximately N seconds` values are parsed and awaited, capped at 15 seconds. Delays longer than 15 seconds stop that provider instead of blocking the request.
- Temporary `408`, `500`, `502`, `503`, and `504` use bounded exponential backoff (`0.5s`, `1.0s`, capped at `2.0s`).
- Gemini `503` is treated as temporary and retried with that backoff.
- Temporary `429` is retried once after the honored delay.
- Exhausted quota markers (`RESOURCE_EXHAUSTED`, `quota exceeded`, `exceeded your current quota`, daily/monthly quota, etc.) stop retries immediately and skip REST fallback after an SDK quota error.
- Provider order remains Groq → Gemini for analysis and verification. Verification calls each configured provider once at workflow level; a usable verdict stops the chain.
- Unusable JSON is not retried identically; redacted diagnostics record content length, finish reason, completion/output tokens, and reasoning/thought tokens.
- No secrets are logged: provider errors pass through `redact_secrets` before logging.

## 7. Verdict, report, and UI changes

- Verdicts remain exactly `SUPPORTED`, `REFUTED`, and `INSUFFICIENT_EVIDENCE`.
- Provider failure always produces `INSUFFICIENT_EVIDENCE` with `providerUnavailable=true`; it never produces `SUPPORTED` or a `VERIFIED` finding.
- `build_verification_report` reports `ai_unverified` / `partial` when a verdict could not be produced, preserves already-completed findings, and reserves `complete` for all findings processed without errors.
- `build_review_comment` always discards unverified generated text and synthesizes the review from PR title/repo/change type/summary/diff scope, supported and uncertain findings, risks, and suggested tests. It always emits:
  - `Overall Assessment`
  - `Key Observations`
  - `Recommendations`
  - `Review Outcome`
- The review never contains `LGTM`, approval language, or auto-merge guidance. It states that manual review is required and briefly explains incomplete verification when applicable.
- The dashboard now renders exactly eight sections in the required order. Changed files and diffs are nested under Affected Modules; verified/uncertain findings are nested under Code Review Findings; the verification strip is compact; and AI Pull Request Review is emphasized.
- `Copy Markdown` remains available. `Post to GitHub` remains disabled and is labeled `Unavailable`, with a tooltip stating that the app has no GitHub write authorization.

## 8. Mocked regression coverage added

| Requirement | Test |
| --- | --- |
| Groq 429 → success after honored wait | `test_groq_langchain_honors_retry_after_then_succeeds` asserts two attempts and a 9-second wait. |
| Groq unrecoverable rate limit | `test_groq_rate_limit_cannot_succeed_is_bounded` asserts `LLM_MAX_ATTEMPTS` calls and no retry storm. |
| Gemini 503 → success | `test_gemini_sdk_503_then_success` asserts one backoff then usable JSON. |
| Gemini quota-exhausted 429 | `test_gemini_quota_exhausted_429_stops_immediately` asserts no REST fallback. |
| Gemini failure → Groq fallback | `test_gemini_failure_then_groq_fallback_in_verification` asserts both provider calls once and a `SUPPORTED` verdict from Groq. |
| Both providers unavailable | `test_both_providers_unavailable_never_marks_finding_supported` asserts `INSUFFICIENT_EVIDENCE`, `providerUnavailable=true`, partial status, no `VERIFIED`, and no false approval. |
| Compact verification prompt | `test_verification_prompt_context_is_compact` asserts the 6,000-character cap and a bounded prompt length. |
| SDK retries disabled | `test_gemini_sdk_internal_retries_are_disabled` captures `HttpOptions.retry_options.attempts == 1`. |
| Final review consistency | `test_final_review_matches_findings_and_never_approves` asserts all four subsections and that finding labels, fixes, risks, and tests appear in the review. |
| No unsupported LGTM/approval | Mocked-flow tests feed `"LGTM"` into the API and assert it never reaches the response. |
| Partial report preservation | `test_partial_report_preserves_completed_findings` asserts completed findings survive and status is `partial`. |
| Frontend section contract | `report renders the eight required sections in exact order` reads `ReportPage.jsx` and checks all eight titles in order. |
| Renamed headings | The same contract test now requires `Summary` and `Verification Status` in positions 2 and 7. |
| Documentation test cases | `test_documentation_change_creates_multiple_contextual_test_cases` asserts three doc-specific cases tied to `docs/api.md`. |
| Code-change test cases | `test_code_change_creates_behavior_edge_and_regression_tests` asserts behavior, edge-case, and regression cases tied to `src/utils.py` and `normalize_class()`. |
| Generic-filler replacement | `test_generic_provider_test_cases_are_replaced_from_diff_context` asserts `Core verification` is replaced by contextual cases. |
| PR #1343 inline code | `test_pr_1343_recommendation_markdown_uses_inline_code` asserts no escaped/emphasized identifiers and consistent inline code. |
| Rendered/copied Markdown parity | Frontend source contract and `reviewMarkdown.test.mjs` assert one normalized string is rendered, copied, and idempotent. |

## 8A. Phase 4 follow-up fixes

The follow-up pass kept the provider, retry, budget, verdict, and LangGraph behavior unchanged. Only the two headings, test-case derivation/rendering, and Markdown normalization paths were changed.

| File | Follow-up change |
| --- | --- |
| `frontend/src/pages/ReportPage.jsx` | Renamed section 2 to `Summary` and section 7 to `Verification Status`; section count, order, icons, descriptions, nesting, and styling are unchanged. |
| `backend/app/services/ai_service.py` | Added diff/function/file-derived test generation; documentation PRs get behavior-vs-implementation, example-vs-behavior, and documented-edge-case checks; code PRs get behavior, edge-case, and regression checks; generic provider fallback cases are discarded and replaced from the diff; no meaningful case is reported explicitly. |
| `backend/app/services/report_service.py` | Normalizes final review Markdown so escaped/emphasized function names become consistent inline code in both the rendered and copied review. |
| `frontend/src/services/reviewMarkdown.mjs` | New shared normalizer used by the review card for rendering and `Copy Markdown`; idempotent and leaves fenced code blocks untouched. |
| `frontend/src/components/ReviewCommentCard.jsx` | Uses the normalized string for both display and clipboard copy. |
| `frontend/src/components/TestCasesCard.jsx` | Filters stale generic filler and states clearly when no meaningful test is derivable. |
| `backend/tests/test_provider_limits.py` | Added documentation, code-change, generic-replacement, and PR #1343 inline-code regression tests. |
| `frontend/src/services/reportSections.test.mjs` | Updated the eight-section contract for the renamed headings and added review-copy/test-card source contracts. |
| `frontend/src/services/reviewMarkdown.test.mjs` | New behavior tests for escaped/emphasized inline code, idempotence, and fenced code preservation. |
| `README.md` / `FINAL_REPORT.md` | Documented the renamed headings, contextual test rules, Markdown normalization, new tests, validation results, and limitations. |

PR #1343 was re-tested with the exact escaped recommendation string `Replace *normalize\_class()* and *normalize\_title()* with normalize_class() and normalize_title().`; the final review now contains `normalize_class()` and `normalize_title()` only as inline code, with no backslashes or literal asterisks.

## 8B. Phase 2 finding-pipeline fixes

The Phase 2 pass kept the existing LangChain/LangGraph architecture, provider order, retry limits, token budgets, eight-section UI, and visual design unchanged.

| File | Phase 2 change |
| --- | --- |
| `backend/app/services/llm_runtime.py` | `extract_json` now evaluates both object and array openers and returns the earliest valid balanced value, so a bare findings array preceded by explanatory text is no longer reduced to one object. |
| `backend/app/agents/pr_analysis_agent.py` | Parser diagnostics record raw/skip counts and reasons; common presentation wrappers are removed only when the path still resolves to a changed file; provider fallback now runs after unusable output or when all parsed items are rejected; a valid empty result remains a distinct successful zero-finding outcome. |
| `backend/app/main.py` | Adds precise `analysisWarnings` for zero findings/provider failure/malformed output/parser rejection/generation error, and a warning when generated findings cannot be verified because SHAs are missing. No API response field was added. |
| `backend/app/services/report_service.py` | Promotes risks/test cases into recommendations only when they name changed paths or diff symbols; the no-findings outcome explicitly says absence of findings does not establish that the PR is safe. |
| `backend/app/services/ai_service.py` | Provider test cases are kept only when tied to a changed path or diff symbol; diff-derived cases still fill gaps and the explicit no-meaningful-test case remains. |
| `backend/tests/test_finding_pipeline_outcomes.py` | New regressions for all finding-outcome paths, parser diagnostics, fallback triggers, evidence-gated recommendations, verification-skipped warnings, and absence of hardcoded PR IDs. |
| `backend/tests/test_provider_limits.py` | Updated the evidence context in the final-review regression after recommendations became evidence-gated. |
| `README.md` / `FINAL_REPORT.md` | Documented the new outcome distinctions and validation results. |

## 9. Complete validation results

Toolchain: Python 3.13, Node.js, npm on Windows PowerShell.

### Backend

```powershell
python -m compileall -q app tests
python -m pytest -q --tb=short
```

- `python -m compileall -q app tests`: **passed, no output/errors**.
- `python -m pytest -q --tb=short`: **88 passed, 8.81s** (baseline was 59 passed; 69 after the original Phase 4 provider fixes; 73 after Phase 4 follow-ups).
- Warnings: 3 non-failing notices:
  1. `pytest-asyncio` config option `asyncio_default_fixture_loop_scope` is unset.
  2. `anyio` uses deprecated `CallSpec2`.
  3. Pydantic `TestCaseItem` is collected as a test class because its name starts with `Test`.

### Frontend

```powershell
npm run lint
npm run build
npm test
```

- `npm run lint` (oxlint): **passed, no warnings/errors**.
- `npm run build` (Vite): **passed**, 40 modules transformed, `dist/index.html` 2.17 kB, CSS 1.25 kB, JS 287.41 kB (85.34 kB gzip), built in 370 ms.
- `npm test` (`node --test src/services/*.test.mjs`): **12 passed, 0 failed** (5 API tests + 4 report-contract tests + 3 Markdown-normalization tests).

### Mocked vs network-dependent

- Mocked: provider limits, retries, quota handling, fallback, graph verification, full FastAPI analysis flow, and frontend API/report source contracts.
- Network-dependent/live GitHub: `backend/test_integration.py` checks `/`, `/health`, invalid URL rejection, a non-existent PR, and two public PRs. These passed during validation without credentials.
- Live Groq/Gemini: **not run**. The user-reported live 429/503 errors were addressed analytically and reproduced with mocks.

## 10. Limitations

- Live Groq/Gemini availability, account quota, and actual post-fix token counts were not re-verified because no real credentials were used.
- Verification remains sequential; parallel fan-out was intentionally not introduced.
- GitHub pagination remains capped at 300 files and 150 commits; larger PRs emit warnings and may be partial.
- Repository context uses GitHub REST plus Python `ast` and regex search by design; no embeddings/vector store were added.
- There is no React component test runner in the supplied project. Section order is enforced by a source-contract test and the production build, but no manual browser walkthrough was performed.
- `Post to GitHub` is intentionally unavailable; no OAuth/write endpoint was added.
- `gemini-3.8-flash` is preserved from the supplied configuration; this report does not assert current live availability for every account.

## 11. Local run instructions

```powershell
# backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# fill GITHUB_TOKEN and/or GROQ_API_KEY/GEMINI_API_KEY locally
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# frontend
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Dashboard: `http://localhost:5173`. Backend API: `http://127.0.0.1:8000`.
