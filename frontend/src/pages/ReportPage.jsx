import { useState, useEffect, useCallback, useRef } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import { analyzePullRequest } from "../services/api";
import SummaryCard from "../components/SummaryCard";
import AffectedModulesChart from "../components/AffectedModulesChart";
import ChangedFilesCard from "../components/ChangedFilesCard";
import RisksCard from "../components/RisksCard";
import TestCasesCard from "../components/TestCasesCard";
import ReviewCommentCard from "../components/ReviewCommentCard";
import VerificationSummaryCard from "../components/VerificationSummaryCard";
import VerifiedFindingsCard from "../components/VerifiedFindingsCard";
import UncertainFindingsCard from "../components/UncertainFindingsCard";

function ReportSection({ title, icon, description, emphasized = false, children }) {
  return (
    <section
      className={`bg-[#22333B] rounded-[6px] p-6 sm:p-7 border ${
        emphasized ? "border-[#C6AC8F]/50" : "border-[#5E503F]/50"
      }`}
    >
      <div className="flex items-center justify-between gap-3 pb-3.5 mb-5 border-b border-[#5E503F]/40">
        <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
          <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
            {icon}
          </span>
          {title}
        </h2>
        {description && (
          <span className="text-[11px] font-mono text-[#C6AC8F]/80 text-right">
            {description}
          </span>
        )}
      </div>
      <div className="space-y-5">{children}</div>
    </section>
  );
}

export default function ReportPage() {
  const location = useLocation();
  const navigate = useNavigate();

  const queryParams = new URLSearchParams(location.search);
  const passedUrl = location.state?.prUrl || queryParams.get("url") || "";
  const hasPrUrl = Boolean(passedUrl);

  const [prData, setPrData] = useState(null);
  const [isLoading, setIsLoading] = useState(hasPrUrl);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState(
    hasPrUrl ? "" : "No GitHub PR URL was supplied for this report.",
  );

  const requestIdRef = useRef(0);
  const controllerRef = useRef(null);
  const activeRef = useRef(true);

  const fetchAnalysis = useCallback(
    async (isBackgroundRegen = false) => {
      if (!activeRef.current) return;

      const requestId = ++requestIdRef.current;
      controllerRef.current?.abort(
        new Error("Superseded by a newer analysis request"),
      );

      const controller = new AbortController();
      controllerRef.current = controller;

      if (!passedUrl) return;

      if (isBackgroundRegen) {
        setIsRegenerating(true);
      } else {
        setIsLoading(true);
      }
      setErrorMessage("");

      try {
        const data = await analyzePullRequest(passedUrl, {
          signal: controller.signal,
        });
        if (requestId !== requestIdRef.current) return;
        setPrData(data);
      } catch (error) {
        if (requestId !== requestIdRef.current) return;
        setPrData(null);
        setErrorMessage(error?.message || "Failed to connect to backend server.");
      } finally {
        if (requestId === requestIdRef.current) {
          setIsLoading(false);
          setIsRegenerating(false);
        }
      }
    },
    [passedUrl],
  );

  useEffect(() => {
    activeRef.current = true;
    if (!passedUrl) return undefined;

    queueMicrotask(() => {
      if (activeRef.current) void fetchAnalysis(false);
    });
    return () => {
      activeRef.current = false;
      requestIdRef.current += 1;
      controllerRef.current?.abort();
    };
  }, [fetchAnalysis, passedUrl]);

  const verificationStatus = prData?.verificationStatus;
  const isFullyVerified = verificationStatus === "complete";
  const githubHref = prData?.githubUrl || passedUrl;
  const safeGithubHref = /^https?:\/\//i.test(githubHref) ? githubHref : "#";

  return (
    <div className="bg-[#0A0908] text-[#EAE0D5] min-h-screen flex flex-col font-sans antialiased selection:bg-[#C6AC8F] selection:text-[#0A0908]">
      {/* Top Navigation Bar */}
      <header className="w-full bg-[#0A0908] border-b border-[#5E503F]/40 sticky top-0 z-50">
        <div className="max-w-[960px] mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <Link
              to="/"
              className="text-[16px] font-bold text-[#EAE0D5] font-mono tracking-tight flex items-center gap-2 hover:text-[#C6AC8F] transition-colors"
            >
              <span className="w-6 h-6 rounded-[3px] bg-[#22333B] border border-[#5E503F]/60 flex items-center justify-center text-[#C6AC8F]">
                <span className="material-symbols-outlined text-[15px]">terminal</span>
              </span>
              <span>ReviewPulse AI</span>
            </Link>
            <nav className="hidden sm:flex items-center gap-5 text-[13px] font-mono">
              <Link to="/" className="text-[#EAE0D5]/70 hover:text-[#C6AC8F] transition-colors">Home</Link>
              <Link to="/report" className="text-[#C6AC8F] font-semibold">Dashboard</Link>
              <Link to="/docs" className="text-[#EAE0D5]/70 hover:text-[#C6AC8F] transition-colors">Docs</Link>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate("/")}
              className="bg-[#C6AC8F] hover:bg-[#d5bc9f] text-[#0A0908] font-semibold text-[12px] font-mono px-3 py-1.5 rounded-[4px] flex items-center gap-1.5 transition-colors cursor-pointer"
              type="button"
            >
              <span className="material-symbols-outlined text-[15px]">add</span>
              <span>New PR</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 w-full max-w-[960px] mx-auto px-6 py-8 space-y-6">
        {errorMessage && (
          <div className="p-3.5 rounded-[4px] bg-[#22333B] border border-[#D68070]/40 text-[#EAE0D5] text-[13px] font-mono flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="material-symbols-outlined text-[18px] text-[#D68070] shrink-0">info</span>
              <div>
                <span className="text-[#D68070] font-semibold">API Error:</span>{" "}
                {errorMessage}
                <span className="text-[#C6AC8F]/80 ml-2">No report data was loaded.</span>
              </div>
            </div>
            {hasPrUrl && (
              <button
                onClick={() => fetchAnalysis(false)}
                disabled={isLoading}
                className="self-start sm:self-auto px-2.5 py-1 rounded-[3px] bg-[#0A0908] hover:bg-[#0A0908]/80 text-[#C6AC8F] text-[12px] font-mono transition-colors cursor-pointer shrink-0 border border-[#5E503F]/60 disabled:opacity-50"
                type="button"
              >
                Retry
              </button>
            )}
          </div>
        )}

        {isLoading ? (
          <div className="bg-[#22333B] rounded-[6px] p-12 border border-[#5E503F]/50 flex flex-col items-center justify-center text-center space-y-4 my-8">
            <div className="w-8 h-8 rounded-full border-2 border-[#C6AC8F] border-t-transparent animate-spin"></div>
            <div className="space-y-1">
              <h2 className="text-[#EAE0D5] text-[16px] font-mono font-semibold">Analyzing Pull Request...</h2>
              <p className="text-[#EAE0D5]/60 text-[13px] font-mono">
                Extracting hunks, evaluating risks &amp; synthesizing review artifact
              </p>
            </div>
          </div>
        ) : !prData ? (
          <div className="bg-[#22333B] rounded-[6px] p-10 border border-[#5E503F]/50 text-center space-y-3">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[28px]">description</span>
            <h2 className="text-[#EAE0D5] text-[16px] font-mono font-semibold">Report unavailable</h2>
            <p className="text-[#EAE0D5]/60 text-[13px] font-mono">
              {hasPrUrl
                ? "The backend did not return a report. Retry the analysis or check the backend status."
                : "Supply a GitHub pull request URL on the home page to generate a report."}
            </p>
            {!hasPrUrl && (
              <Link
                to="/"
                className="inline-block mt-2 px-3 py-1.5 rounded-[3px] bg-[#C6AC8F] text-[#0A0908] text-[12px] font-mono font-semibold"
              >
                Enter PR URL
              </Link>
            )}
          </div>
        ) : (
          <>
            {/* 1. Pull Request Overview */}
            <ReportSection
              title="Pull Request Overview"
              icon="article"
              description={`PR #${prData.prNumber}`}
            >
              <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-6">
                <div className="space-y-3 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[2px] bg-[#0A0908] text-[#C6AC8F] border border-[#5E503F]/60 font-mono text-[11px] font-semibold uppercase">
                      <span className="w-1.5 h-1.5 rounded-full bg-[#C6AC8F]"></span>
                      {prData.status || "OPEN"}
                    </span>
                    <span className="text-[13px] font-mono text-[#EAE0D5]/70">PR #{prData.prNumber}</span>
                    <span className="text-[#5E503F]">·</span>
                    <span
                      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[2px] bg-[#0A0908] border font-mono text-[11px] ${
                        isFullyVerified
                          ? "border-[#8CA88E]/50 text-[#8CA88E]"
                          : "border-[#C6AC8F]/50 text-[#C6AC8F]"
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${isFullyVerified ? "bg-[#8CA88E]" : "bg-[#C6AC8F]"}`}></span>
                      {verificationStatus
                        ? `API RESPONSE · ${verificationStatus.toUpperCase()}`
                        : "API RESPONSE · UNVERIFIED"}
                    </span>
                  </div>
                  <h1 className="text-[20px] sm:text-[23px] font-semibold text-[#EAE0D5] leading-snug tracking-tight font-sans">
                    {prData.title}
                  </h1>
                  <p className="text-[13px] font-mono text-[#EAE0D5]/70">
                    <span className="text-[#EAE0D5] font-medium">{prData.repoName}</span>
                    <span className="mx-2 text-[#5E503F]">/</span>
                    <span>opened by </span>
                    <span className="text-[#C6AC8F]">@{prData.author}</span>
                  </p>
                  <p className="text-[12px] font-mono text-[#EAE0D5]/60">
                    +{prData.linesAdded} / -{prData.linesRemoved} across {prData.filesChanged} file(s)
                  </p>
                </div>
                <div className="shrink-0 pt-0.5">
                  <a
                    className="bg-[#0A0908] hover:bg-[#0A0908]/80 border border-[#5E503F]/60 hover:border-[#C6AC8F]/70 text-[#EAE0D5] text-[12px] font-mono px-3.5 py-2 rounded-[4px] flex items-center gap-1.5 transition-colors"
                    href={safeGithubHref}
                    rel="noopener noreferrer"
                    target="_blank"
                  >
                    <span>View on GitHub</span>
                    <span className="material-symbols-outlined text-[15px] text-[#C6AC8F]">open_in_new</span>
                  </a>
                </div>
              </div>
              {Array.isArray(prData.analysisWarnings) && prData.analysisWarnings.length > 0 && (
                <div className="p-3 rounded-[4px] bg-[#0A0908]/60 border border-[#5E503F]/60 text-[12px] font-mono text-[#EAE0D5]/70 space-y-1">
                  {prData.analysisWarnings.map((warning, index) => (
                    <p key={`${index}-${warning}`}>• {warning}</p>
                  ))}
                </div>
              )}
            </ReportSection>

            {/* 2. Summary */}
            <ReportSection title="Summary" icon="subject" description={prData.changeType}>
              <SummaryCard
                embedded
                summary={prData.summary}
                changeType={prData.changeType}
                filesChanged={prData.filesChanged}
                linesAdded={prData.linesAdded}
                linesRemoved={prData.linesRemoved}
                estimatedReviewTime={prData.estimatedReviewTime}
              />
            </ReportSection>

            {/* 3. Affected Modules */}
            <ReportSection title="Affected Modules" icon="account_tree" description="Modules and changed files">
              <AffectedModulesChart embedded affectedModules={prData.affectedModules} />
              <div className="pt-5 border-t border-[#5E503F]/30">
                <ChangedFilesCard embedded changedFiles={prData.changedFiles} />
              </div>
            </ReportSection>

            {/* 4. Code Review Findings */}
            <ReportSection
              title="Code Review Findings"
              icon="bug_report"
              emphasized
              description="Actionable issues"
            >
              <VerifiedFindingsCard
                embedded
                findings={prData.verifiedFindings || []}
                verificationStatus={verificationStatus}
              />
              {Array.isArray(prData.uncertainFindings) && prData.uncertainFindings.length > 0 && (
                <div className="pt-5 border-t border-[#5E503F]/30">
                  <UncertainFindingsCard embedded findings={prData.uncertainFindings} />
                </div>
              )}
            </ReportSection>

            {/* 5. Potential Risks & Considerations */}
            <ReportSection title="Potential Risks & Considerations" icon="warning">
              <RisksCard embedded risks={prData.risks} />
            </ReportSection>

            {/* 6. Suggested Test Cases */}
            <ReportSection title="Suggested Test Cases" icon="checklist">
              <TestCasesCard embedded testCases={prData.testCases} />
            </ReportSection>

            {/* 7. Verification Status */}
            <ReportSection
              title="Verification Status"
              icon="analytics"
              description={verificationStatus ? verificationStatus.toUpperCase() : "UNAVAILABLE"}
            >
              {prData.verificationMetrics ? (
                <VerificationSummaryCard
                  metrics={prData.verificationMetrics}
                  analysisMode={prData.analysisMode}
                  verificationStatus={verificationStatus}
                />
              ) : (
                <p className="text-[13px] font-mono text-[#EAE0D5]/60">
                  Internal verification metrics were unavailable for this report.
                </p>
              )}
            </ReportSection>

            {/* 8. AI Pull Request Review */}
            <ReportSection title="AI Pull Request Review" icon="rate_review" emphasized description="Developer-facing review">
              <ReviewCommentCard
                embedded
                reviewComment={prData.reviewComment}
                onRegenerate={() => fetchAnalysis(true)}
                isRegenerating={isRegenerating}
              />
            </ReportSection>
          </>
        )}
      </main>
    </div>
  );
}
