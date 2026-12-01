import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import Navbar from "../components/Navbar";
import BackendStatusBadge from "../components/BackendStatusBadge";

const CHEVRON_ROWS = [
  "  > > >   > > >   > > >",
  "    > > >   > > >   > > >",
  "      > > >   > > >   > > >",
  "        > > >   > > >   > > >",
  "          > > >   > > >   > > >",
  "        > > >   > > >   > > >",
  "      > > >   > > >   > > >",
  "    > > >   > > >   > > >",
  "  > > >   > > >   > > >",
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "GitHub PR",
    description: "Target repository pull request reference",
  },
  {
    step: "02",
    title: "Fetch changes",
    description: "Extract patch hunks and file manifests",
  },
  {
    step: "03",
    title: "Analyze diff",
    description: "Verify findings and assess module impact",
  },
  {
    step: "04",
    title: "Generate review",
    description: "Synthesize developer-grade Markdown review",
  },
];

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
    const githubPrRegex =
      /^(?:https?:\/\/)?(?:www\.)?github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/pull\/\d+(?:\/[^\s?#]*)?(?:\?[^\s#]*)?(?:#\S*)?$/i;
    if (!githubPrRegex.test(trimmed)) {
      setErrorMessage(
        "Please enter a valid GitHub PR URL (e.g., https://github.com/owner/repo/pull/123)",
      );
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
    <div className="bg-[#000000] text-[#eeeeee] font-mono min-h-screen flex flex-col justify-between antialiased selection:bg-[#da5c2c] selection:text-[#eeeeee]">
      <Navbar />

      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-12 sm:py-20 space-y-12">
        {/* Hero Block */}
        <section className="bg-[#111111] border border-[#202020] rounded-[2px] p-6 sm:p-10 relative overflow-hidden">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-10">
            {/* Left-aligned terminal prompt + headline + form */}
            <div className="flex-1 max-w-[700px] space-y-6 z-10">
              <div className="space-y-3">
                <p className="text-[13px] font-mono text-[#b4b4b4]">
                  <span className="text-[#eeeeee] font-bold">~/</span>{" "}
                  pr-review-assistant --analyze-pr
                </p>
                <h1 className="text-[28px] sm:text-[32px] font-normal text-[#eeeeee] leading-[1.25] tracking-normal">
                  Analyze a Pull Request
                </h1>
                <p className="text-[14px] text-[#b4b4b4] leading-[1.71] max-w-[620px]">
                  Inspect diff complexity, verify findings against code evidence,
                  evaluate operational risks, and export concise Markdown code
                  reviews.
                </p>
              </div>

              {/* URL Input + Primary CTA */}
              <form onSubmit={handleSubmit} className="space-y-3">
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                  <div className="flex-1 flex items-center bg-[#111111] border border-[#3a3a3a] focus-within:border-[#d9d9d9] rounded-[2px] px-3 transition-colors">
                    <span className="text-[#606060] text-[13px] font-mono mr-2.5 select-none">
                      &gt;
                    </span>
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
                      className="w-full bg-transparent border-none text-[#eeeeee] font-mono text-[14px] placeholder:text-[#606060] focus:ring-0 focus:outline-none py-2.5"
                    />
                  </div>

                  <button
                    id="analyze-btn"
                    type="submit"
                    disabled={isLoading}
                    className="px-4 py-2.5 bg-[#da5c2c] hover:bg-[#c55024] text-[#eeeeee] font-bold text-[16px] font-mono rounded-[2px] transition-colors flex items-center justify-center whitespace-nowrap cursor-pointer disabled:opacity-60"
                  >
                    {isLoading ? "Fetching..." : "Analyze PR →"}
                  </button>
                </div>

                {errorMessage && (
                  <div className="px-3 py-2 bg-[#191919] border border-[#3a3a3a] rounded-[2px] text-[12px] font-mono text-[#eeeeee]">
                    <span className="text-[#b4b4b4] mr-2">[ERR]</span>
                    {errorMessage}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] font-mono text-[#606060]">
                  <span>
                    Example:{" "}
                    <button
                      type="button"
                      onClick={() =>
                        handleFillExample(
                          "https://github.com/supabase/auth-js/pull/842",
                        )
                      }
                      className="text-[#eeeeee] underline underline-offset-4 hover:text-[#b4b4b4] transition-colors cursor-pointer"
                    >
                      supabase/auth-js#842
                    </button>
                  </span>
                  <span className="hidden sm:inline-block text-[#606060]">
                    [ENTER] submit · [REST] GitHub PR URL
                  </span>
                </div>

                {isLoading && (
                  <div className="px-3 py-2 bg-[#191919] border border-[#202020] rounded-[2px] text-[#b4b4b4] text-[13px] font-mono">
                    &gt; Fetching PR metadata &amp; unified diff...
                  </div>
                )}
              </form>
            </div>

            {/* Subtle low-contrast >>> ASCII chevron decoration on the right */}
            <div
              aria-hidden="true"
              className="hidden lg:block select-none pointer-events-none font-mono text-[12px] leading-[1.6] text-[#3a3a3a] whitespace-pre shrink-0 pr-2"
            >
              {CHEVRON_ROWS.join("\n")}
            </div>
          </div>
        </section>

        {/* Workflow Sequence */}
        <section className="space-y-4">
          <div className="flex items-center justify-between border-b border-[#202020] pb-2">
            <span className="text-[12px] font-mono text-[#606060] uppercase">
              EXECUTION PIPELINE
            </span>
            <span className="text-[12px] font-mono text-[#606060]">
              4 STAGES
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {WORKFLOW_STEPS.map((item) => (
              <div
                key={item.step}
                className="bg-[#111111] border border-[#202020] rounded-[2px] p-6 space-y-2"
              >
                <span className="text-[12px] font-mono text-[#606060] block">
                  [{item.step}]
                </span>
                <h2 className="text-[16px] font-mono font-bold text-[#eeeeee]">
                  {item.title}
                </h2>
                <p className="text-[13px] font-mono text-[#b4b4b4] leading-[1.6]">
                  {item.description}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="w-full bg-[#000000] border-t border-[#202020] py-6">
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-[12px] font-mono text-[#606060]">
          <div className="flex items-center gap-3">
            <span className="text-[#eeeeee] font-bold">PR-Review-Assistant</span>
            <span>·</span>
            <BackendStatusBadge />
          </div>
          <div className="flex items-center gap-5 text-[#b4b4b4]">
            <Link to="/report" className="hover:text-[#eeeeee] transition-colors">
              Dashboard
            </Link>
            <Link to="/docs" className="hover:text-[#eeeeee] transition-colors">
              Docs
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
