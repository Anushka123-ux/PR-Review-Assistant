import { Link } from "react-router-dom";

export default function DocsPage() {
  return (
    <div className="bg-[#0A0908] text-[#EAE0D5] font-sans min-h-screen flex flex-col antialiased selection:bg-[#C6AC8F] selection:text-[#0A0908]">
      {/* Navbar */}
      <header className="w-full border-b border-[#5E503F]/40 bg-[#0A0908] sticky top-0 z-50">
        <div className="max-w-[960px] mx-auto px-6 h-14 flex items-center justify-between">
          <Link
            to="/"
            className="text-[16px] font-bold text-[#EAE0D5] font-mono tracking-tight flex items-center gap-2 hover:text-[#C6AC8F] transition-colors"
          >
            <span className="w-6 h-6 rounded-[3px] bg-[#22333B] border border-[#5E503F]/60 flex items-center justify-center text-[#C6AC8F]">
              <span className="material-symbols-outlined text-[15px]">terminal</span>
            </span>
            <span>ReviewPulse AI</span>
          </Link>
          <nav className="flex items-center gap-6 text-[13px] font-mono">
            <Link to="/" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Home
            </Link>
            <Link to="/report" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Dashboard
            </Link>
            <Link to="/docs" className="text-[#C6AC8F] font-semibold">
              Docs
            </Link>
          </nav>
        </div>
      </header>

      {/* Docs Content */}
      <main className="flex-1 w-full max-w-[960px] mx-auto px-6 py-10 space-y-8">
        <div>
          <span className="text-[11px] font-mono text-[#C6AC8F] tracking-wider uppercase block mb-1">
            Documentation
          </span>
          <h1 className="text-[26px] sm:text-[30px] font-semibold text-[#EAE0D5] tracking-tight">
            ReviewPulse AI Architecture &amp; Usage
          </h1>
          <p className="text-[15px] text-[#EAE0D5]/70 mt-2 font-sans">
            Technical guide on how ReviewPulse fetches PR metadata, parses unified diffs, and synthesizes review comments.
          </p>
        </div>

        {/* Section 1: Quickstart */}
        <section className="bg-[#22333B] rounded-[6px] p-6 border border-[#5E503F]/50 space-y-3">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] font-mono uppercase tracking-wide flex items-center gap-2 pb-2 border-b border-[#5E503F]/40">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">bolt</span>
            Quickstart
          </h2>
          <p className="text-[14px] text-[#EAE0D5]/90 leading-relaxed font-sans">
            Pass any valid GitHub Pull Request URL into the input field on the landing page or trigger an analysis programmatically via our FastAPI endpoint:
          </p>
          <pre className="p-3 rounded-[4px] bg-[#0A0908] border border-[#5E503F]/50 font-mono text-[12px] text-[#C6AC8F] overflow-x-auto">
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
        <section className="bg-[#22333B] rounded-[6px] p-6 border border-[#5E503F]/50 space-y-4">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] font-mono uppercase tracking-wide flex items-center gap-2 pb-2 border-b border-[#5E503F]/40">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">account_tree</span>
            Analysis Pipeline
          </h2>
          <div className="space-y-3 text-[13px] font-mono">
            <div className="p-3 bg-[#0A0908]/60 border border-[#5E503F]/40 rounded-[4px]">
              <span className="text-[#C6AC8F] font-semibold mr-2">01. Ingestion:</span>
              <span className="text-[#EAE0D5]/80 font-sans">Queries GitHub REST API (`/repos/{'{owner}'}/{'{repo}'}/pulls/{'{pull_number}'}`) for PR details and diff patches.</span>
            </div>
            <div className="p-3 bg-[#0A0908]/60 border border-[#5E503F]/40 rounded-[4px]">
              <span className="text-[#C6AC8F] font-semibold mr-2">02. Diff &amp; Module Parser:</span>
              <span className="text-[#EAE0D5]/80 font-sans">Computes hunk line changes, additions, deletions, affected files, and module percentage breakdowns.</span>
            </div>
            <div className="p-3 bg-[#0A0908]/60 border border-[#5E503F]/40 rounded-[4px]">
              <span className="text-[#C6AC8F] font-semibold mr-2">03. Reasoning Engine:</span>
              <span className="text-[#EAE0D5]/80 font-sans">Identifies critical risks (security, breaking changes, missing tests) and produces targeted verification scenarios.</span>
            </div>
            <div className="p-3 bg-[#0A0908]/60 border border-[#5E503F]/40 rounded-[4px]">
              <span className="text-[#C6AC8F] font-semibold mr-2">04. Review Synthesis:</span>
              <span className="text-[#EAE0D5]/80 font-sans">Builds a developer-facing markdown review with Overall Assessment, Key Observations, Recommendations and Review Outcome. Copy it for your own GitHub comment workflow.</span>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
