import { useState } from "react";

const severityColors = {
  CRITICAL: "text-[#FF6B6B] bg-[#FF6B6B]/15 border-[#FF6B6B]/40",
  HIGH: "text-[#D68070] bg-[#A34836]/20 border-[#A34836]/40",
  MEDIUM: "text-[#C6AC8F] bg-[#C6AC8F]/15 border-[#C6AC8F]/35",
  LOW: "text-[#EAE0D5]/80 bg-[#5E503F]/25 border-[#5E503F]/50",
};

const categoryIcons = {
  Bug: "bug_report",
  Security: "shield",
  Performance: "speed",
  Maintainability: "build",
  Logic: "psychology",
  Other: "info",
};

export default function VerifiedFindingsCard({ findings = [], verificationStatus, embedded = false }) {
  const [expandedItems, setExpandedItems] = useState({});

  const safeFindings = Array.isArray(findings) ? findings : [];

  const toggleExpand = (key) => {
    setExpandedItems((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  if (safeFindings.length === 0) {
    return (
      <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
        {embedded && (
          <h3 className="text-[13px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2 mb-3">
            <span className="material-symbols-outlined text-[#8CA88E] text-[17px]">
              verified
            </span>
            Supported Findings
          </h3>
        )}
        <div className="flex items-center gap-2.5 p-4 rounded-[4px] bg-[#0A0908]/40 border border-[#5E503F]/30">
          <span className="material-symbols-outlined text-[#8CA88E] text-[20px]">
            check_circle
          </span>
          <p className="text-[14px] text-[#C6AC8F] font-mono">
            {verificationStatus === "complete"
              ? "No verified code issues found."
              : "No verified findings are available yet. Verification may be incomplete or still require manual review."}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      <div className="flex items-center justify-between pb-3.5 mb-5 border-b border-[#5E503F]/40">
        {embedded ? (
          <h3 className="text-[13px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#8CA88E] text-[17px]">
              verified
            </span>
            Supported Findings
          </h3>
        ) : (
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#8CA88E] text-[18px]">
              verified
            </span>
            Verified Findings
          </h2>
        )}
        <span className="text-[12px] font-mono text-[#8CA88E]">
          {safeFindings.length} confirmed
        </span>
      </div>

      <div className="space-y-3">
        {safeFindings.map((finding, idx) => {
          const findingKey = finding?.findingId || `finding-${idx}`;
          const isExpanded = !!expandedItems[findingKey];
          const severity = (finding.severity || "MEDIUM").toUpperCase();
          const category = finding.category || "Other";
          const badgeClass = severityColors[severity] || severityColors.MEDIUM;
          const icon = categoryIcons[category] || "info";

          return (
            <div
              key={findingKey}
              className="rounded-[4px] bg-[#0A0908]/50 border border-[#5E503F]/40 overflow-hidden transition-colors hover:border-[#5E503F]/70"
            >
              {/* Finding Header */}
              <div
                onClick={() => toggleExpand(findingKey)}
                className="p-3.5 flex items-start gap-3 cursor-pointer select-none"
              >
                <span className="material-symbols-outlined text-[16px] text-[#C6AC8F] shrink-0 mt-0.5">
                  {isExpanded ? "expand_more" : "chevron_right"}
                </span>

                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <span
                      className={`inline-block px-2 py-0.5 rounded-[2px] text-[10px] font-mono uppercase font-semibold border ${badgeClass}`}
                    >
                      {severity}
                    </span>
                    <span className="text-[11px] font-mono text-[#C6AC8F] flex items-center gap-1">
                      <span className="material-symbols-outlined text-[14px]">
                        {icon}
                      </span>
                      {category}
                    </span>
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-[2px] text-[10px] font-mono bg-[#8CA88E]/15 text-[#8CA88E] border border-[#8CA88E]/30">
                      <span className="w-1 h-1 rounded-full bg-[#8CA88E]"></span>
                      VERIFIED
                    </span>
                  </div>

                  <h3 className="text-[14px] font-semibold text-[#EAE0D5] font-mono leading-snug">
                    {finding.title}
                  </h3>

                  <p className="text-[12px] font-mono text-[#EAE0D5]/60 mt-1 truncate">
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
              </div>

              {/* Expanded Detail */}
              {isExpanded && (
                <div className="px-4 pb-4 pt-0 border-t border-[#5E503F]/30 space-y-3">
                  <div className="mt-3">
                    <span className="text-[11px] font-mono text-[#C6AC8F]/70 uppercase block mb-1">
                      Description
                    </span>
                    <p className="text-[13px] text-[#EAE0D5]/90 leading-relaxed font-sans">
                      {finding.description}
                    </p>
                  </div>

                  {finding.codeSnippet && (
                    <div>
                      <span className="text-[11px] font-mono text-[#C6AC8F]/70 uppercase block mb-1">
                        Code
                      </span>
                      <pre className="p-2.5 rounded-[4px] bg-[#0A0908] border border-[#5E503F]/40 font-mono text-[12px] text-[#C6AC8F] overflow-x-auto max-h-[200px]">
                        <code>{finding.codeSnippet}</code>
                      </pre>
                    </div>
                  )}

                  {finding.suggestedFix && (
                    <div>
                      <span className="text-[11px] font-mono text-[#C6AC8F]/70 uppercase block mb-1">
                        Suggested Fix
                      </span>
                      <p className="text-[13px] text-[#8CA88E] leading-relaxed font-sans">
                        {finding.suggestedFix}
                      </p>
                    </div>
                  )}

                  {finding.verificationReason && (
                    <div>
                      <span className="text-[11px] font-mono text-[#C6AC8F]/70 uppercase block mb-1">
                        Verification Evidence
                      </span>
                      <p className="text-[12px] text-[#EAE0D5]/70 leading-relaxed font-mono italic">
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
