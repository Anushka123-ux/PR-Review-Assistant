import { useState } from "react";
import AxiomTag from "./AxiomTag";

export default function VerifiedFindingsCard({
  findings = [],
  verificationStatus,
  embedded = false,
}) {
  const [expandedItems, setExpandedItems] = useState({});

  const safeFindings = Array.isArray(findings) ? findings : [];

  const toggleExpand = (key) => {
    setExpandedItems((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  if (safeFindings.length === 0) {
    return (
      <div
        className={
          embedded
            ? "space-y-4"
            : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-4"
        }
      >
        <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
          <h3 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono">
            Supported Findings
          </h3>
          <AxiomTag label="0 CONFIRMED" tone="low" />
        </div>
        <div className="p-6 sm:p-8 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c]">
          <p className="text-[14px] text-[#b4b4b4] font-mono leading-[1.71]">
            {verificationStatus === "complete"
              ? "[OK] No verified code issues found."
              : "[INFO] No verified findings are available yet. Verification may be incomplete or still require manual review."}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      className={
        embedded
          ? "space-y-4"
          : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-5"
      }
    >
      <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
        <h3 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono">
          {embedded ? "Supported Findings" : "Verified Findings"}
        </h3>
        <span className="text-[12px] font-mono text-[#b4b4b4]">
          {safeFindings.length} confirmed
        </span>
      </div>

      <div className="space-y-4">
        {safeFindings.map((finding, idx) => {
          const findingKey = finding?.findingId || `finding-${idx}`;
          const isExpanded = !!expandedItems[findingKey];
          const severity = (finding.severity || "MEDIUM").toUpperCase();
          const category = (finding.category || "Other").toUpperCase();

          return (
            <div
              key={findingKey}
              className="rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] overflow-hidden"
            >
              {/* Finding Header */}
              <button
                type="button"
                onClick={() => toggleExpand(findingKey)}
                className="w-full p-6 sm:p-7 flex items-start gap-3 cursor-pointer text-left hover:bg-[#111111]/40 transition-colors"
              >
                <span className="font-mono text-[12px] text-[#b4b4b4] shrink-0 mt-1">
                  {isExpanded ? "[-]" : "[+]"}
                </span>

                <div className="flex-1 min-w-0 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <AxiomTag label={severity} level={severity} />
                    <AxiomTag label="VERIFIED" tone="verified" />
                    <span className="text-[12px] font-mono text-[#606060] uppercase">
                      {category}
                    </span>
                  </div>

                  <h4 className="text-[18px] font-normal text-[#eeeeee] font-mono leading-[1.4]">
                    {finding.title}
                  </h4>

                  <p className="text-[12px] font-mono text-[#606060] truncate">
                    {finding.filePath}
                    {finding.lineStart && (
                      <span>
                        :{finding.lineStart}
                        {finding.lineEnd && finding.lineEnd !== finding.lineStart
                          ? `-${finding.lineEnd}`
                          : ""}
                      </span>
                    )}
                  </p>
                </div>
              </button>

              {/* Expanded Detail */}
              {isExpanded && (
                <div className="px-6 sm:px-7 pb-6 sm:pb-7 pt-4 border-t border-[#202020] space-y-4">
                  <div className="space-y-1.5">
                    <span className="text-[12px] font-mono text-[#606060] uppercase block">
                      Description
                    </span>
                    <p className="text-[14px] text-[#b4b4b4] leading-[1.71] font-mono">
                      {finding.description}
                    </p>
                  </div>

                  {finding.codeSnippet && (
                    <div className="space-y-1.5">
                      <span className="text-[12px] font-mono text-[#606060] uppercase block">
                        Code
                      </span>
                      <pre className="p-4 rounded-[2px] bg-[#000000] border border-[#202020] font-mono text-[12px] text-[#eeeeee] overflow-x-auto max-h-[220px] leading-[1.6]">
                        <code>{finding.codeSnippet}</code>
                      </pre>
                    </div>
                  )}

                  {finding.suggestedFix && (
                    <div className="space-y-1.5">
                      <span className="text-[12px] font-mono text-[#606060] uppercase block">
                        Suggested Fix
                      </span>
                      <p className="text-[14px] text-[#eeeeee] leading-[1.71] font-mono">
                        {finding.suggestedFix}
                      </p>
                    </div>
                  )}

                  {finding.verificationReason && (
                    <div className="p-4 rounded-[2px] bg-[#111111] border border-[#202020] space-y-1">
                      <span className="text-[12px] font-mono text-[#606060] uppercase block">
                        Verification Evidence
                      </span>
                      <p className="text-[13px] text-[#b4b4b4] leading-[1.6] font-mono">
                        {finding.verificationReason}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
