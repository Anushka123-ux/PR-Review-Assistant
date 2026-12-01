import { Link } from "react-router-dom";
import Navbar from "../components/Navbar";

const PIPELINE_STEPS = [
  {
    id: "01",
    label: "Ingestion",
    detail:
      "Queries GitHub REST API (/repos/{owner}/{repo}/pulls/{pull_number}) for PR metadata and unified diff patches.",
  },
  {
    id: "02",
    label: "Diff & Module Parser",
    detail:
      "Computes hunk line changes, additions, deletions, affected files, and module percentage breakdowns.",
  },
  {
    id: "03",
    label: "Reasoning Engine",
    detail:
      "Analyzes diffs via Gemini/Groq and runs a LangGraph iterative verification loop against live repository context to eliminate hallucinations.",
  },
  {
    id: "04",
    label: "Review Synthesis",
    detail:
      "Builds a developer-facing markdown review with Overall Assessment, Key Observations, Recommendations and Review Outcome. Copy it for your own GitHub comment workflow.",
  },
];

export default function DocsPage() {
  return (
    <div className="bg-[#000000] text-[#eeeeee] font-mono min-h-screen flex flex-col antialiased selection:bg-[#da5c2c] selection:text-[#eeeeee]">
      <Navbar />

      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-10 space-y-8">
        <div className="space-y-2 border-b border-[#202020] pb-6">
          <span className="text-[12px] font-mono text-[#606060] uppercase block">
            ~/ docs / architecture
          </span>
          <h1 className="text-[24px] sm:text-[32px] font-normal text-[#eeeeee] leading-[1.25]">
            PR-Review-Assistant Architecture &amp; Usage
          </h1>
          <p className="text-[14px] text-[#b4b4b4] leading-[1.71]">
            Technical guide on how PR-Review-Assistant fetches PR metadata, parses unified
            diffs, and synthesizes evidence-backed review comments.
          </p>
        </div>

        {/* Section 1: Quickstart */}
        <section className="bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
            <h2 className="text-[18px] font-normal text-[#eeeeee] uppercase">
              01 · Quickstart
            </h2>
            <span className="text-[12px] text-[#606060]">HTTP / JSON</span>
          </div>
          <p className="text-[14px] text-[#b4b4b4] leading-[1.71]">
            Pass any valid GitHub Pull Request URL into the input field on the
            landing page or trigger an analysis programmatically via our FastAPI
            endpoint:
          </p>
          <pre className="p-4 rounded-[2px] bg-[#000000] border border-[#202020] font-mono text-[12px] text-[#eeeeee] overflow-x-auto leading-[1.6]">
            <code>
              {`POST /api/analyze-pr
Content-Type: application/json

{
  "url": "https://github.com/owner/repo/pull/123"
}`}
            </code>
          </pre>
        </section>

        {/* Section 2: Pipeline Sequence */}
        <section className="bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
            <h2 className="text-[18px] font-normal text-[#eeeeee] uppercase">
              02 · Analysis Pipeline
            </h2>
            <span className="text-[12px] text-[#606060]">4 STAGES</span>
          </div>
          <div className="space-y-3">
            {PIPELINE_STEPS.map((step) => (
              <div
                key={step.id}
                className="p-6 bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] rounded-[2px] space-y-1.5"
              >
                <div className="text-[13px] font-mono font-bold text-[#eeeeee]">
                  [{step.id}] {step.label}
                </div>
                <p className="text-[13px] text-[#b4b4b4] leading-[1.65]">
                  {step.detail}
                </p>
              </div>
            ))}
          </div>
        </section>

        <div>
          <Link
            to="/"
            className="inline-block px-4 py-2.5 rounded-[2px] border border-[#3a3a3a] hover:border-[#d9d9d9] text-[#eeeeee] text-[14px] font-mono transition-colors"
          >
            Back to Home →
          </Link>
        </div>
      </main>
    </div>
  );
}
