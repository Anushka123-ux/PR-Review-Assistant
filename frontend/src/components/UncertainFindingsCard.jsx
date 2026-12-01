import AxiomTag from "./AxiomTag";

export default function UncertainFindingsCard({
  findings = [],
  embedded = false,
}) {
  const safeFindings = Array.isArray(findings) ? findings : [];

  if (safeFindings.length === 0) {
    return null;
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
          Uncertain Findings
        </h3>
        <span className="text-[12px] font-mono text-[#606060]">
          {safeFindings.length} need manual review
        </span>
      </div>

      {/* Warning Banner */}
      <div className="p-4 rounded-[2px] bg-[#111111] border border-[#3a3a3a] flex items-start gap-3">
        <span className="text-[12px] font-mono font-bold text-[#eeeeee] shrink-0">
          [WARN]
        </span>
        <p className="text-[12px] text-[#b4b4b4] font-mono leading-[1.6]">
          Insufficient evidence — these findings could not be fully verified or
          refuted. Manual review recommended before treating as confirmed issues.
        </p>
      </div>

      <div className="space-y-4">
        {safeFindings.map((finding, idx) => {
          const severity = (finding.severity || "MEDIUM").toUpperCase();

          return (
            <div
              key={finding.findingId || idx}
              className="p-6 sm:p-7 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] space-y-2.5"
            >
              <div className="flex flex-wrap items-center gap-2">
                <AxiomTag label={severity} level={severity} />
                <AxiomTag label="UNCERTAIN" tone="medium" />
                <span className="text-[12px] font-mono text-[#606060] uppercase">
                  {finding.category || "Other"}
                </span>
              </div>

              <h4 className="text-[18px] font-normal text-[#eeeeee] font-mono leading-[1.4]">
                {finding.title}
              </h4>

              <p className="text-[12px] font-mono text-[#606060]">
                {finding.filePath}
                {finding.lineStart && `:${finding.lineStart}`}
              </p>

              <p className="text-[14px] text-[#b4b4b4] leading-[1.71] font-mono">
                {finding.description}
              </p>

              {finding.verificationReason && (
                <div className="p-4 rounded-[2px] bg-[#111111] border border-[#202020]">
                  <p className="text-[12px] text-[#7e7e7e] font-mono leading-[1.6]">
                    {finding.verificationReason}
                  </p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
