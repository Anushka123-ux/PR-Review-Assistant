import { useState, useEffect, useCallback, useRef } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import { analyzePullRequest } from "../services/api";
import Navbar from "../components/Navbar";
import AxiomTag from "../components/AxiomTag";
import SummaryCard from "../components/SummaryCard";
import AffectedModulesChart from "../components/AffectedModulesChart";
import ChangedFilesCard from "../components/ChangedFilesCard";
import RisksCard from "../components/RisksCard";
import TestCasesCard from "../components/TestCasesCard";
import ReviewCommentCard from "../components/ReviewCommentCard";
import VerificationSummaryCard from "../components/VerificationSummaryCard";
import VerifiedFindingsCard from "../components/VerifiedFindingsCard";
import UncertainFindingsCard from "../components/UncertainFindingsCard";

const WORKSPACE_TABS = [
  { id: "overview", label: "Overview & Risks" },
  { id: "findings", label: "Verified Findings" },
  { id: "diffs", label: "Changed Diffs" },
  { id: "tests", label: "Test Cases" },
  { id: "markdown", label: "Markdown Export" },
];

function resolveMetricCount(metricsObj, keys, fallback = 0) {
  if (metricsObj && typeof metricsObj === "object") {
    for (const key of keys) {
      const value = metricsObj[key];
      if (value !== undefined && value !== null && value !== "") {
        const numeric = Number(value);
        if (Number.isFinite(numeric)) {
          return numeric;
        }
      }
    }
  }
  return Number.isFinite(fallback) ? fallback : 0;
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
  const [activeTab, setActiveTab] = useState("overview");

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

  const verificationStatus =
    prData?.verificationStatus ?? prData?.verification_status;
  const analysisMode = prData?.analysisMode ?? prData?.analysis_mode;
  const githubHref = prData?.githubUrl || passedUrl;
  const safeGithubHref = /^https?:\/\//i.test(githubHref) ? githubHref : "#";

  const verifiedFindingsList = Array.isArray(prData?.verifiedFindings)
    ? prData.verifiedFindings
    : Array.isArray(prData?.verified_findings)
      ? prData.verified_findings
      : [];
  const uncertainFindingsList = Array.isArray(prData?.uncertainFindings)
    ? prData.uncertainFindings
    : Array.isArray(prData?.uncertain_findings)
      ? prData.uncertain_findings
      : [];

  const verifiedCount = verifiedFindingsList.length;
  const uncertainCount = uncertainFindingsList.length;
  const rawVerificationMetrics =
    prData?.verificationMetrics ?? prData?.verification_metrics ?? null;
  const normalizedVerificationMetrics = {
    verifiedCount: resolveMetricCount(
      rawVerificationMetrics,
      ["verifiedCount", "supportedCount", "verified_count", "verified"],
      verifiedCount,
    ),
    refutedCount: resolveMetricCount(
      rawVerificationMetrics,
      ["refutedCount", "refuted_count", "refuted"],
      0,
    ),
    uncertainCount: resolveMetricCount(
      rawVerificationMetrics,
      ["uncertainCount", "uncertain_count", "uncertain"],
      uncertainCount,
    ),
  };
  const diffCount = Array.isArray(prData?.changedFiles)
    ? prData.changedFiles.length
    : 0;
  const testCount = Array.isArray(prData?.testCases)
    ? prData.testCases.length
    : 0;

  const getTabCount = (tabId) => {
    if (tabId === "findings") return verifiedCount + uncertainCount;
    if (tabId === "diffs") return diffCount;
    if (tabId === "tests") return testCount;
    return null;
  };

  return (
    <div className="bg-[#000000] text-[#eeeeee] min-h-screen flex flex-col font-mono antialiased selection:bg-[#da5c2c] selection:text-[#eeeeee]">
      <Navbar
        rightSlot={
          <button
            onClick={() => navigate("/")}
            className="bg-[#da5c2c] hover:bg-[#c55024] text-[#eeeeee] font-bold text-[12px] font-mono px-3 py-1.5 rounded-[2px] transition-colors cursor-pointer"
            type="button"
          >
            New PR →
          </button>
        }
      />

      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-8 space-y-6">
        {errorMessage && (
          <div className="p-4 rounded-[2px] bg-[#111111] border border-[#3a3a3a] text-[#eeeeee] text-[13px] font-mono flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="space-y-1 sm:space-y-0">
              <span className="font-bold mr-2">[API ERROR]</span>
              <span className="text-[#b4b4b4]">{errorMessage}</span>
              <span className="text-[#606060] ml-2">
                No report data was loaded.
              </span>
            </div>
            {hasPrUrl && (
              <button
                onClick={() => fetchAnalysis(false)}
                disabled={isLoading}
                className="self-start sm:self-auto px-3 py-1.5 rounded-[2px] bg-transparent border border-[#3a3a3a] hover:border-[#d9d9d9] text-[#eeeeee] text-[12px] font-mono transition-colors cursor-pointer shrink-0 disabled:opacity-50"
                type="button"
              >
                Retry →
              </button>
            )}
          </div>
        )}

        {isLoading ? (
          <div className="bg-[#111111] rounded-[2px] p-12 border border-[#202020] flex flex-col items-start justify-center space-y-3">
            <span className="text-[12px] font-mono text-[#606060] uppercase">
              [RUNNING]
            </span>
            <h2 className="text-[#eeeeee] text-[20px] font-normal font-mono">
              Analyzing Pull Request...
            </h2>
            <p className="text-[#b4b4b4] text-[14px] font-mono">
              &gt; Extracting hunks, verifying findings &amp; synthesizing Markdown review
            </p>
          </div>
        ) : !prData ? (
          <div className="bg-[#111111] rounded-[2px] p-10 border border-[#202020] space-y-4">
            <span className="text-[12px] font-mono text-[#606060] uppercase block">
              [EMPTY]
            </span>
            <h2 className="text-[#eeeeee] text-[20px] font-normal font-mono">
              Report unavailable
            </h2>
            <p className="text-[#b4b4b4] text-[14px] font-mono">
              {hasPrUrl
                ? "The backend did not return a report. Retry the analysis or check the backend status."
                : "Supply a GitHub pull request URL on the home page to generate a report."}
            </p>
            {!hasPrUrl && (
              <Link
                to="/"
                className="inline-block px-4 py-2.5 rounded-[2px] bg-[#da5c2c] hover:bg-[#c55024] text-[#eeeeee] text-[14px] font-mono font-bold transition-colors"
              >
                Enter PR URL →
              </Link>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            {/* Compact PR Overview Header */}
            <section className="bg-[#111111] rounded-[2px] p-6 border border-[#202020] space-y-4">
              <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
                <div className="space-y-2.5 flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <AxiomTag
                      label={prData.status || "OPEN"}
                      tone="verified"
                    />
                    <span className="text-[12px] font-mono text-[#b4b4b4]">
                      PR #{prData.prNumber}
                    </span>
                    <span className="text-[#3a3a3a]">·</span>
                    <AxiomTag
                      label={
                        verificationStatus
                          ? `VERIFICATION · ${verificationStatus.toUpperCase()}`
                          : "API RESPONSE · UNVERIFIED"
                      }
                      level={verificationStatus}
                    />
                  </div>

                  <h1 className="text-[20px] sm:text-[24px] font-normal text-[#eeeeee] leading-[1.33] font-mono">
                    {prData.title}
                  </h1>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-mono text-[#b4b4b4]">
                    <span className="text-[#eeeeee]">{prData.repoName}</span>
                    <span className="text-[#3a3a3a]">/</span>
                    <span>opened by @{prData.author}</span>
                    <span className="text-[#3a3a3a]">·</span>
                    <span>
                      +{prData.linesAdded} / -{prData.linesRemoved} across{" "}
                      {prData.filesChanged} file(s)
                    </span>
                  </div>
                </div>

                <div className="shrink-0">
                  <a
                    className="inline-block bg-transparent border border-[#3a3a3a] hover:border-[#d9d9d9] text-[#eeeeee] text-[13px] font-mono px-4 py-2 rounded-[2px] transition-colors"
                    href={safeGithubHref}
                    rel="noopener noreferrer"
                    target="_blank"
                  >
                    View on GitHub →
                  </a>
                </div>
              </div>

              {Array.isArray(prData.analysisWarnings) &&
                prData.analysisWarnings.length > 0 && (
                  <div className="p-3 rounded-[2px] bg-[#191919] border border-[#3a3a3a] text-[12px] font-mono text-[#b4b4b4] space-y-1">
                    {prData.analysisWarnings.map((warning, index) => (
                      <p key={`${index}-${warning}`}>
                        <span className="text-[#eeeeee] mr-2">[WARN]</span>
                        {warning}
                      </p>
                    ))}
                  </div>
                )}
            </section>

            {/* Tabbed Analysis Workspace */}
            <section className="bg-[#111111] rounded-[2px] border border-[#202020]">
              {/* Horizontal Monospaced Tab Bar */}
              <div
                role="tablist"
                aria-label="PR Analysis Sections"
                className="flex items-center overflow-x-auto border-b border-[#202020] px-4 sm:px-6 bg-[#111111]"
              >
                {WORKSPACE_TABS.map((tab) => {
                  const isActive = activeTab === tab.id;
                  const count = getTabCount(tab.id);

                  return (
                    <button
                      key={tab.id}
                      role="tab"
                      aria-selected={isActive}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`px-4 py-3.5 text-[12px] sm:text-[13px] font-mono whitespace-nowrap cursor-pointer border-b-2 transition-colors flex items-center gap-2 ${
                        isActive
                          ? "border-[#eeeeee] text-[#eeeeee] font-bold"
                          : "border-transparent text-[#606060] hover:text-[#b4b4b4]"
                      }`}
                    >
                      <span>{tab.label}</span>
                      {count !== null && (
                        <span className="text-[11px] text-[#606060]">
                          [{count}]
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Active Tab Panel (only active section renders at once) */}
              <div role="tabpanel" className="p-6 sm:p-8">
                {activeTab === "overview" && (
                  <div className="space-y-8">
                    <div className="space-y-3">
                      <h2 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono pb-2 border-b border-[#202020]">
                        Summary
                      </h2>
                      <SummaryCard
                        embedded
                        summary={prData.summary}
                        changeType={prData.changeType}
                        filesChanged={prData.filesChanged}
                        linesAdded={prData.linesAdded}
                        linesRemoved={prData.linesRemoved}
                        estimatedReviewTime={prData.estimatedReviewTime}
                      />
                    </div>

                    <div className="space-y-3">
                      <h2 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono pb-2 border-b border-[#202020]">
                        Affected Modules
                      </h2>
                      <AffectedModulesChart
                        embedded
                        affectedModules={prData.affectedModules}
                      />
                    </div>

                    <div className="space-y-3">
                      <h2 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono pb-2 border-b border-[#202020]">
                        Potential Risks &amp; Considerations
                      </h2>
                      <RisksCard embedded risks={prData.risks} />
                    </div>

                    <div className="space-y-3">
                      <h2 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono pb-2 border-b border-[#202020]">
                        Verification Status
                      </h2>
                      <VerificationSummaryCard
                        metrics={normalizedVerificationMetrics}
                        analysisMode={analysisMode}
                        verificationStatus={verificationStatus}
                      />
                    </div>
                  </div>
                )}

                {activeTab === "findings" && (
                  <div className="space-y-8">
                    <VerifiedFindingsCard
                      embedded
                      findings={verifiedFindingsList}
                      verificationStatus={verificationStatus}
                    />
                    {uncertainFindingsList.length > 0 && (
                      <div className="pt-6 border-t border-[#202020]">
                        <UncertainFindingsCard
                          embedded
                          findings={uncertainFindingsList}
                        />
                      </div>
                    )}
                  </div>
                )}

                {activeTab === "diffs" && (
                  <ChangedFilesCard
                    embedded
                    changedFiles={prData.changedFiles}
                  />
                )}

                {activeTab === "tests" && (
                  <TestCasesCard embedded testCases={prData.testCases} />
                )}

                {activeTab === "markdown" && (
                  <ReviewCommentCard
                    embedded
                    reviewComment={prData.reviewComment}
                    markdownReview={prData.markdownReview}
                    onRegenerate={() => fetchAnalysis(true)}
                    isRegenerating={isRegenerating}
                  />
                )}
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
