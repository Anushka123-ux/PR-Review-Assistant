export default function UncertainFindingsCard({ findings = [], embedded = false }) {
  const safeFindings = Array.isArray(findings) ? findings : [];

  if (safeFindings.length === 0) {
    return null;
  }

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#C6AC8F]/30"}>
      <div className="flex items-center justify-between pb-3.5 mb-5 border-b border-[#5E503F]/40">
        {embedded ? (
          <h3 className="text-[13px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[17px]">
              help_outline
            </span>
            Uncertain Findings
          </h3>
        ) : (
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              help_outline
            </span>
            Uncertain Findings
          </h2>
        )}
        <span className="text-[12px] font-mono text-[#C6AC8F]">
          {safeFindings.length} need manual review
        </span>
      </div>

      {/* Warning Banner */}
      <div className="mb-4 p-3 rounded-[4px] bg-[#C6AC8F]/10 border border-[#C6AC8F]/30 flex items-start gap-2.5">
        <span className="material-symbols-outlined text-[#C6AC8F] text-[18px] shrink-0 mt-0.5">
          warning
        </span>
        <p className="text-[12px] text-[#C6AC8F] font-mono leading-relaxed">
          Insufficient evidence — these findings could not be fully verified or
          refuted. Manual review recommended before treating as confirmed issues.
        </p>
      </div>

      <div className="space-y-2.5">
        {safeFindings.map((finding, idx) => {
          const severity = (finding.severity || "MEDIUM").toUpperCase();

          return (
            <div
              key={finding.findingId || idx}
              className="p-3.5 rounded-[4px] bg-[#0A0908]/40 border border-[#5E503F]/40"
            >
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <span className="inline-block px-2 py-0.5 rounded-[2px] text-[10px] font-mono uppercase font-semibold border text-[#C6AC8F] bg-[#C6AC8F]/10 border-[#C6AC8F]/30">
                  {severity}
                </span>
                <span className="text-[11px] font-mono text-[#EAE0D5]/60">
                  {finding.category || "Other"}
                </span>
                <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded-[2px] text-[10px] font-mono bg-[#C6AC8F]/10 text-[#C6AC8F] border border-[#C6AC8F]/25">
                  <span className="w-1 h-1 rounded-full bg-[#C6AC8F]"></span>
                  UNCERTAIN
                </span>
              </div>

              <h3 className="text-[13px] font-semibold text-[#EAE0D5] font-mono mb-1">
                {finding.title}
              </h3>

              <p className="text-[12px] font-mono text-[#EAE0D5]/50 mb-2">
                {finding.filePath}
                {finding.lineStart && `:${finding.lineStart}`}
              </p>

              <p className="text-[13px] text-[#EAE0D5]/80 leading-relaxed font-sans">
                {finding.description}
              </p>

              {finding.verificationReason && (
                <p className="mt-2 text-[12px] text-[#C6AC8F]/80 font-mono italic">
                  {finding.verificationReason}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
