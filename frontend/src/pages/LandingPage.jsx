import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";

export default function LandingPage() {
  const [prUrl, setPrUrl] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const navigate = useNavigate();

  const handleFillExample = (url) => {
    setPrUrl(url);
    setErrorMessage("");
  };

  const handleSubmit = (e) => {
    if (e) e.preventDefault();
    const trimmed = prUrl.trim();

    if (!trimmed) {
      setErrorMessage("Please enter a GitHub Pull Request URL");
      return;
    }

    // Match the backend's strict GitHub PR URL validation.
    const githubPrRegex = /^(?:https?:\/\/)?(?:www\.)?github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/pull\/\d+(?:\/[^\s?#]*)?(?:\?[^\s#]*)?(?:#\S*)?$/i;
    if (!githubPrRegex.test(trimmed)) {
      setErrorMessage("Please enter a valid GitHub PR URL (e.g., https://github.com/owner/repo/pull/123)");
      return;
    }

    setErrorMessage("");
    setIsLoading(true);

    // Provide a smooth feedback transition before navigating
    setTimeout(() => {
      navigate(`/report?url=${encodeURIComponent(trimmed)}`, {
        state: { prUrl: trimmed },
      });
    }, 450);
  };

  return (
    <div className="bg-[#0A0908] text-[#EAE0D5] font-sans min-h-screen flex flex-col justify-between antialiased selection:bg-[#C6AC8F] selection:text-[#0A0908]">
      {/* Restrained Navbar */}
      <header className="w-full border-b border-[#5E503F]/40 bg-[#0A0908]">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          {/* Brand Logo / Wordmark */}
          <Link
            to="/"
            className="flex items-center gap-2.5 text-[#EAE0D5] font-medium hover:text-[#C6AC8F] transition-colors"
          >
            <div className="w-7 h-7 rounded-[4px] bg-[#22333B] border border-[#5E503F]/60 flex items-center justify-center text-[#C6AC8F]">
              <span className="material-symbols-outlined text-[17px]">terminal</span>
            </div>
            <span className="text-[16px] tracking-tight font-semibold font-mono">
              ReviewPulse AI
            </span>
            <span className="hidden sm:inline-block text-[#5E503F] text-[13px] font-mono">
              / pr-engine
            </span>
          </Link>

          {/* Navigation Links */}
          <nav className="flex items-center gap-6 text-[14px] font-mono">
            <Link to="/" className="text-[#C6AC8F] font-semibold">
              Home
            </Link>
            <Link to="/report" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Dashboard
            </Link>
            <Link to="/docs" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Docs
            </Link>
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 flex flex-col justify-center items-center px-6 sm:px-10 py-16 sm:py-24 w-full max-w-4xl mx-auto">
        {/* Section Lead */}
        <div className="text-center space-y-3 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-[4px] bg-[#22333B]/60 border border-[#5E503F]/50 text-[#C6AC8F] text-[12px] font-mono mb-2">
            <span>PULL REQUEST INTELLIGENCE ENGINE</span>
          </div>
          <h1 className="text-[#EAE0D5] text-[28px] sm:text-[34px] font-semibold tracking-tight text-center leading-[1.25]">
            Analyze a Pull Request
          </h1>
          <p className="text-[#EAE0D5]/70 text-[15px] sm:text-[16px] text-center leading-relaxed font-sans">
            Inspect diff complexity, evaluate security and operational risks, and generate concise code review drafts for any public or private repository.
          </p>
        </div>

        {/* Technical Input Container */}
        <div className="w-full max-w-[640px] mt-10">
          <form className="w-full" onSubmit={handleSubmit}>
            <div
              className={`w-full bg-[#22333B] border rounded-[6px] p-2 flex flex-col sm:flex-row items-stretch sm:items-center gap-2 transition-colors ${
                errorMessage
                  ? "border-[#D68070]"
                  : "border-[#5E503F] focus-within:border-[#C6AC8F]"
              }`}
            >
              {/* GitHub Prefix Icon */}
              <div className="pl-3 hidden sm:flex items-center text-[#C6AC8F]/80 pointer-events-none">
                <svg
                  aria-hidden="true"
                  className="w-4 h-4 fill-current"
                  viewBox="0 0 16 16"
                >
                  <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"></path>
                </svg>
              </div>

              {/* Input Element */}
              <input
                id="pr-url-input"
                type="text"
                value={prUrl}
                onChange={(e) => {
                  setPrUrl(e.target.value);
                  if (errorMessage) setErrorMessage("");
                }}
                placeholder="https://github.com/owner/repo/pull/123"
                spellCheck="false"
                autoComplete="off"
                className="flex-1 bg-transparent border-none text-[#EAE0D5] font-mono text-[14px] placeholder:text-[#EAE0D5]/40 focus:ring-0 focus:outline-none px-3 py-2"
              />

              {/* Tan Primary Action Button */}
              <button
                id="analyze-btn"
                type="submit"
                disabled={isLoading}
                className="h-[38px] px-5 bg-[#C6AC8F] hover:bg-[#d5bc9f] active:scale-[0.99] text-[#0A0908] font-semibold text-[13px] font-mono rounded-[4px] transition-colors flex items-center justify-center gap-1.5 whitespace-nowrap cursor-pointer disabled:opacity-60"
              >
                <span>{isLoading ? "Fetching..." : "Analyze PR"}</span>
                <span className="material-symbols-outlined text-[16px]">
                  {isLoading ? "progress_activity" : "arrow_forward"}
                </span>
              </button>
            </div>
          </form>

          {/* Validation error */}
          {errorMessage && (
            <p className="mt-2.5 px-1 text-[12px] font-mono text-[#D68070]">
              {errorMessage}
            </p>
          )}

          {/* Example helper */}
          <div className="mt-3 px-1 flex items-center justify-between text-[#5E503F] text-[12px] font-mono">
            <span>
              Example:{" "}
              <button
                type="button"
                onClick={() =>
                  handleFillExample(
                    "https://github.com/supabase/auth-js/pull/842"
                  )
                }
                className="text-[#C6AC8F] hover:underline underline-offset-2 transition-colors cursor-pointer"
              >
                supabase/auth-js#842
              </button>
            </span>
            <span className="hidden sm:inline-block text-[#EAE0D5]/40">
              Press Enter to run
            </span>
          </div>

          {/* Loading status notification */}
          {isLoading && (
            <div className="mt-4 px-4 py-2.5 rounded-[4px] bg-[#22333B] border border-[#5E503F]/60 text-[#C6AC8F] text-[13px] font-mono flex items-center gap-2.5 justify-center">
              <span className="material-symbols-outlined text-[16px] animate-spin">
                progress_activity
              </span>
              <span>Fetching PR metadata &amp; diff...</span>
            </div>
          )}
        </div>

        {/* Technical Workflow Sequence (01, 02, 03, 04) */}
        <div className="mt-20 w-full max-w-3xl pt-10 border-t border-[#5E503F]/40">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
            <div className="space-y-1">
              <span className="text-[12px] font-mono text-[#C6AC8F] block font-semibold">01</span>
              <span className="text-[14px] font-mono text-[#EAE0D5] block">GitHub PR</span>
              <p className="text-[12px] text-[#EAE0D5]/60 font-sans leading-snug">Target repository pull request reference</p>
            </div>
            <div className="space-y-1">
              <span className="text-[12px] font-mono text-[#C6AC8F] block font-semibold">02</span>
              <span className="text-[14px] font-mono text-[#EAE0D5] block">Fetch changes</span>
              <p className="text-[12px] text-[#EAE0D5]/60 font-sans leading-snug">Extract patch hunks and file manifests</p>
            </div>
            <div className="space-y-1">
              <span className="text-[12px] font-mono text-[#C6AC8F] block font-semibold">03</span>
              <span className="text-[14px] font-mono text-[#EAE0D5] block">Analyze diff</span>
              <p className="text-[12px] text-[#EAE0D5]/60 font-sans leading-snug">Assess risks and module impact</p>
            </div>
            <div className="space-y-1">
              <span className="text-[12px] font-mono text-[#C6AC8F] block font-semibold">04</span>
              <span className="text-[14px] font-mono text-[#EAE0D5] block">Generate review</span>
              <p className="text-[12px] text-[#EAE0D5]/60 font-sans leading-snug">Synthesize human-grade review comment</p>
            </div>
          </div>
        </div>
      </main>


    </div>
  );
}

