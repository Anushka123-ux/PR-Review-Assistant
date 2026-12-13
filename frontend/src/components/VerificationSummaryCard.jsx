import AxiomTag from "./AxiomTag";

export default function VerificationSummaryCard({
  metrics = {},
  analysisMode,
  verificationStatus,
}) {
  const safeMetrics = metrics && typeof metrics === "object" ? metrics : {};
  const {
    verifiedCount = 0,
    refutedCount = 0,
    uncertainCount = 0,
  } = safeMetrics;

  const statusLabels = {
    complete: "Verification complete",
    partial: "Verification incomplete — manual review needed",
    failed: "Verification failed — manual review needed",
    skipped: "Verification skipped",
    no_findings: "No findings to verify",
  };

  const statusText =
    statusLabels[verificationStatus] ||
    verificationStatus ||
    "Verification unavailable";

  const totalFindings = verifiedCount + refutedCount + uncertainCount;
  const badgeLabel =
    totalFindings === 0 && (!analysisMode || analysisMode === "ai_unverified")
      ? "NO FINDINGS"
      : analysisMode
        ? analysisMode.replaceAll("_", " ")
        : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[13px] font-mono text-[#b4b4b4]">{statusText}</p>
        {badgeLabel && <AxiomTag label={badgeLabel} tone="default" />}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-left">
        <div className="p-6 rounded-[2px] bg-[#191919] border border-[#202020]">
          <span className="text-[24px] font-bold text-[#eeeeee] font-mono block">
            {verifiedCount}
          </span>
          <span className="text-[12px] font-mono text-[#606060] uppercase">
            [VERIFIED]
          </span>
        </div>
        <div className="p-6 rounded-[2px] bg-[#191919] border border-[#202020]">
          <span className="text-[24px] font-bold text-[#b4b4b4] font-mono block">
            {refutedCount}
          </span>
          <span className="text-[12px] font-mono text-[#606060] uppercase">
            [REFUTED]
          </span>
        </div>
        <div className="p-6 rounded-[2px] bg-[#191919] border border-[#202020]">
          <span className="text-[24px] font-bold text-[#b4b4b4] font-mono block">
            {uncertainCount}
          </span>
          <span className="text-[12px] font-mono text-[#606060] uppercase">
            [UNCERTAIN]
          </span>
        </div>
      </div>
    </div>
  );
}
