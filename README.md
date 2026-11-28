# ReviewPulse AI — AI Pull Request Review Assistant

A developer-facing Pull Request review assistant built with **FastAPI**, **LangChain**, **LangGraph**, and **React**.

ReviewPulse AI produces a concrete, evidence-based review from the PR diff, findings, risks, and suggested tests. Internal hard/LLM verification remains a secondary signal: it labels findings `SUPPORTED`, `REFUTED`, or `INSUFFICIENT_EVIDENCE`, but provider failures never become approvals and never turn a finding into `VERIFIED`. The generated review does not approve or auto-merge a pull request.

---

## 1. System Architecture

The following diagram illustrates the complete end-to-end dataflow and verification lifecycle:

```mermaid
flowchart TD
    User([User]) -->|Submits GitHub PR URL| Frontend[React Frontend]
    Frontend -->|POST /api/analyze-pr| FastAPI[FastAPI Backend]

    subgraph Phase1["Phase 1: Initial Processing (Runs Once per PR)"]
        FastAPI --> GitHubSvc["GitHub Service & Diff Parser"]
        GitHubSvc -->|PR Metadata & Bounded Diff| LangChainAgent["LangChain Initial Analysis Agent (Groq)"]
        LangChainAgent --> FindingsList["Structured Initial Findings List (Stable IDs)"]
        LangChainAgent -.->|Gemini fallback| FindingsList
    end

    subgraph Phase2["Phase 2: LangGraph Per-Finding Verification Loop"]
        FindingsList --> LoadNode["Node: Load Next Finding"]
        LoadNode --> ContextNode["Node: Retrieve Repo Context (GitHub API + AST)"]
        ContextNode --> HardVerifyNode["Node: Deterministic Hard Verification (Files, Lines, Snippets)"]
        
        HardVerifyNode -->|Hard Check Failed| RefutedHandler["Node: Handle Refuted (Exclude from Report)"]
        HardVerifyNode -->|Hard Check Passed| LLMVerifyNode["Node: LLM Verification (Evidence Challenge)"]

        LLMVerifyNode --> RouteVerdict{"Conditional Routing: Verdict?"}
        RouteVerdict -->|SUPPORTED| SupportedHandler["Node: Handle Supported (Mark Kept)"]
        RouteVerdict -->|REFUTED| RefutedHandler
        RouteVerdict -->|INSUFFICIENT_EVIDENCE| RetryCheck{"Retry Count < 2?"}

        RetryCheck -->|Yes| RetryNode["Node: Expand Context & Retry"]
        RetryNode --> ContextNode
        RetryCheck -->|No| UncertainHandler["Node: Handle Uncertain (Flag Manual Review)"]

        SupportedHandler --> NextFinding{"More Findings?"}
        RefutedHandler --> NextFinding
        UncertainHandler --> NextFinding
        NextFinding -->|Yes| LoadNode
        NextFinding -->|No| FinalizeNode["Node: Finalize Findings & Compute Metrics"]
    end

    subgraph Phase3["Phase 3: Report Synthesis & UI Presentation"]
        FinalizeNode --> ReportService["Report Aggregation Service"]
        ReportService --> APIResponse["PRAnalysisResponse (Backward Compatible)"]
        APIResponse --> Frontend
        Frontend --> Dashboard["React Dashboard (Eight-Section Evidence Report)"]
    end
```

---

## 2. Technology Stack

- **Backend Framework:** FastAPI, Uvicorn, Pydantic v2 (camelCase aliases for frontend compatibility)
- **AI Orchestration & Verification:** LangGraph (StateGraph, conditional routing, cyclic retry loop)
- **LLM Layer:** LangChain Core, LangChain Groq (`openai/gpt-oss-120b`)
- **Fallback AI Providers:** Google Gemini (`gemini-3.8-flash` via `google-genai`, then REST), deterministic Git-heuristic engine
- **Code Context & Search:** GitHub REST API (`httpx`), Python `ast` analysis for Python files, regex text search
- **Frontend Dashboard:** React 19, Vite 8, React Router 7, Tailwind CSS (warm dark aesthetic)
- **Testing:** `pytest`, `pytest-asyncio`, `TestClient`

> [!NOTE]
> **Lightweight Retrieval Notice**: ReviewPulse AI purposely does **NOT** use vector databases (Chroma, FAISS, Pinecone) or embedding models. It relies on lightweight, repository-aware deterministic context retrieval via the GitHub REST API and Python AST at exact PR commit revisions (`base_sha` and `head_sha`).

---

## 3. Key Concepts & Architecture Decisions

### A. LangChain's Role
LangChain handles the initial analysis stage (`app/agents/pr_analysis_agent.py`). It feeds the PR title, description, commit history, and bounded diff hunks to Groq (`openai/gpt-oss-120b`) with strict JSON schema instructions, yielding validated `Finding` models equipped with deterministic, stable finding IDs (`F-<hash>`). Gemini is used when Groq is unavailable or unparseable.

### B. LangGraph's Role
LangGraph orchestrates the state machine (`app/graph/workflow.py`). It maintains a shared `VerificationState` TypedDict and sequentially evaluates each finding across dedicated nodes:
1. `load_next_finding`
2. `retrieve_context`
3. `hard_verify`
4. `llm_verify`
5. `handle_supported`
6. `handle_refuted`
7. `retry_context`
8. `handle_uncertain`
9. `finalize`

### C. Hard Verification vs. LLM Verification
- **Hard Verification (Deterministic):** Validates that referenced files exist in the commit tree, verifies that referenced line numbers fall within the actual file length, and checks that code snippets match actual source lines. If a finding cites a non-existent file or fabricated code, it is immediately marked `REFUTED` without consuming LLM tokens.
- **LLM Verification (Semantic):** Sends the finding and actual retrieved source code to the verification model. The model must return one of three strict verdicts:
  - `SUPPORTED`: Code confirms the bug or vulnerability exists.
  - `REFUTED`: Code proves the issue is invalid or already handled.
  - `INSUFFICIENT_EVIDENCE`: Available context is inconclusive.

### D. Conditional Retries (Max 2 Attempts)
If a finding receives `INSUFFICIENT_EVIDENCE`, the workflow extracts missing context hints (e.g. caller functions, middleware, or test files), retrieves expanded context, and retries verification. If still uncertain after 2 retries, it is placed under **Code Review Findings** as uncertain with a manual review warning.

### E. Provider Fallback Strategy
ReviewPulse AI operates resiliently:
1. **Primary Provider:** Groq (`openai/gpt-oss-120b`), bounded to 2 attempts
2. **Secondary Provider:** Google Gemini (`gemini-3.8-flash`), SDK then REST
3. **Tertiary Provider:** Deterministic rule-based Git heuristic analysis

Gemini SDK-internal retries are disabled (`HttpRetryOptions(attempts=1)`); only bounded application retries run. Groq and Gemini honor `Retry-After` / `retryDelay` up to 15 seconds, use short exponential backoff for temporary `5xx`/`408` responses, and stop immediately on exhausted quota. Verification tries each configured provider at most once at the workflow level. If both LLM providers fail, findings remain `INSUFFICIENT_EVIDENCE` with `providerUnavailable=true`; reports become `ai_unverified`/`partial`, and findings are never marked verified.

### F. Report Structure
The dashboard always renders exactly eight sections in this order:

1. Pull Request Overview
2. Summary
3. Affected Modules
4. Code Review Findings
5. Potential Risks & Considerations
6. Suggested Test Cases
7. Verification Status
8. AI Pull Request Review

The final review comment always contains `Overall Assessment`, `Key Observations`, `Recommendations`, and `Review Outcome`, built from actual PR context. `Copy Markdown` remains available; `Post to GitHub` is permanently disabled because the app has no GitHub write authorization.

Suggested Test Cases are derived from the supplied diff, changed files, functions, and PR description. Documentation-only changes receive checks for documented behavior vs implementation, examples vs real behavior, and documented edge cases. Code changes receive behavior, edge-case, and regression tests. Generic titles such as `Core verification` are discarded; when no meaningful test can be derived, the report states that limitation instead of inventing one.

Review Markdown is normalized before display and copy. Escaped or emphasized identifiers such as `*normalize\_class()*` become consistent inline code (`normalize_class()`), so the rendered review and `Copy Markdown` output agree.

Structured finding generation now distinguishes successful zero findings, provider failure, malformed output, parser rejection, generation error, and skipped verification through precise `analysisWarnings` without adding a response field. A valid empty provider result is not treated as a failure, but an unusable response or a payload whose items all fail evidence validation falls back from Groq to Gemini without changing provider order, retry limits, or token budgets. Parser skips are counted and explained instead of being silent. Risks and test cases are only promoted into final recommendations when they reference changed paths or symbols from the supplied diff; the final review still states that absence of findings does not prove the PR is safe.

### G. Phase 4 Token Budget Changes
| Budget | Before | After |
| --- | ---: | ---: |
| Verification output tokens | 2048 | 1024 |
| Verification prompt evidence | 12,000 chars | 6,000 chars |
| Retrieved repository context | 30,000 chars | 8,000 chars |
| Findings-analysis diff | 18,000 chars | 12,000 chars |
| General-analysis diff | up to 18,000 chars | 12,000 chars |

Compact evidence excludes a full-file dump when exact relevant lines are already present, eliminating duplicated line content that inflated verification prompts.

---

## 4. Environment Configuration

Create a `.env` file inside `backend/.env`:

```env
# Copy backend/.env.example. Values are intentionally blank in the distribution.
GITHUB_TOKEN=
GROQ_API_KEY=
GEMINI_API_KEY=
```

---

## 5. Setup & Running Instructions

### Backend (FastAPI)
```bash
# Navigate to backend directory
cd backend

# Create and activate virtual environment
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the backend server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- API Base URL: `http://127.0.0.1:8000`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

### Frontend (React + Vite)
```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```
- Application Dashboard: `http://localhost:5173`

---

## 6. Testing

The backend suite covers data models, deterministic hard checks, structured-finding parsing, the real compiled LangGraph, all FastAPI endpoints, bounded provider behavior, and a fully mocked end-to-end analysis flow.

**Mocked:** all provider/retry, verification, graph, and mocked-analysis-flow tests. No live Groq or Gemini calls are made and no live quota is consumed.

**Network-dependent / live GitHub:** `backend/test_integration.py` checks `/`, `/health`, URL validation, a non-existent PR, and two public GitHub PR URLs through the real GitHub REST client. Those calls passed during validation without credentials. They do not require Groq/Gemini keys because the heuristic fallback covers analysis when keys are absent.

Run backend tests:
```bash
# From the backend directory
python -m compileall -q app tests
python -m pytest -q
```

Run frontend tests, lint, and production build:
```bash
# From the frontend directory
npm test
npm run lint
npm run build
```

### Test Coverage Highlights:
- `test_models.py`: Validates `Finding` models and camelCase aliases.
- `test_findings_parser.py`: Accepts arrays/aliases/path variants, rejects malformed findings, and verifies order-independent IDs.
- `test_provider_limits.py`: Verifies bounded budgets, Groq 429→success, bounded Groq rate-limit failure, Gemini 503→success, Gemini quota exhaustion, SDK retry disabling, Gemini→Groq fallback, both providers unavailable, honest review consistency, partial-report preservation, contextual documentation/code test cases, generic-test replacement, and clean PR #1343 inline-code recommendations.
- `test_verification.py`: Tests deterministic hard checks and strict verdict parsing.
- `test_compiled_graph.py`: Executes the real compiled LangGraph with mocked retrieval/LLM nodes, including retries, stale-verdict clearing, and partial-result recovery.
- `test_workflow.py`: Validates routing helpers and metrics computation.
- `test_mocked_analysis_flow.py`: Exercises `POST /api/analyze-pr` with all external services mocked, including no-approval assertions.
- `test_finding_pipeline_outcomes.py`: Covers bare-array JSON extraction, parser skip diagnostics, Groq→Gemini fallback after unusable or fully rejected output, successful zero findings, provider failure, malformed output, verification-skipped warnings, evidence-gated recommendations, and absence of hardcoded PR IDs in application code.
- `frontend/src/services/*.test.mjs`: Verifies API abort/timeout/detail handling, the exact eight-section report contract, consistent rendered/copied Markdown, test-card generic-filler filtering, and idempotent inline-code normalization.

---

## 7. Known Limitations & Next Steps

1. **GitHub Rate Limits:** Unauthenticated requests are limited to 60/hr. Configure `GITHUB_TOKEN` in `backend/.env` for 5,000 requests/hr.
2. **Token Budgeting:** Diff context is capped at 24,000 characters; analysis prompts at roughly 30,000 characters; analysis diffs at 12,000 characters; verification evidence at 6,000 characters; and verification output at 1,024 tokens. Omitted content is reported in `analysisWarnings`.
3. **Sequential Execution:** The verification graph processes findings sequentially for stability. Parallel fan-out via LangGraph `Send` API can be introduced in future iterations.
4. **No GitHub Write Access:** `Post to GitHub` is disabled by design. Use `Copy Markdown` and post through your own authorized workflow.
5. **Model Availability:** `openai/gpt-oss-120b` and `gemini-3.8-flash` are preserved from the supplied configuration. Live model availability and account quota were not re-verified in this phase.
6. **Frontend Component Tests:** The supplied project has no React component test runner. Section order is enforced by a source-contract test and the production build; no manual browser walkthrough was performed.
