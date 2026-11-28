export default function VerificationSummaryCard({
  metrics,
  analysisMode,
  verificationStatus,
}) {
  if (!metrics) return null;

  const {
    verifiedCount = 0,
    refutedCount = 0,
    uncertainCount = 0,
  } = metrics;

  const statusLabels = {
    complete: "Verification complete",
    partial: "Verification incomplete — manual review needed",
    failed: "Verification failed — manual review needed",
    skipped: "Verification skipped",
    no_findings: "No findings to verify",
  };

  const statusText = statusLabels[verificationStatus] || verificationStatus || "Verification unavailable";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[12px] font-mono text-[#EAE0D5]/70">{statusText}</p>
        {analysisMode && (
          <span className="text-[10px] font-mono uppercase text-[#C6AC8F]/80 border border-[#5E503F]/50 px-2 py-0.5 rounded-[2px]">
            {analysisMode.replaceAll("_", " ")}
          </span>
        )}
      </div>
      <div className="grid grid-cols-3 gap-3 text-center">
        <div className="p-3 rounded-[4px] bg-[#8CA88E]/10 border border-[#8CA88E]/25">
          <span className="text-[20px] font-bold text-[#8CA88E] font-mono block">{verifiedCount}</span>
          <span className="text-[10px] font-mono text-[#8CA88E]/80 uppercase">Verified</span>
        </div>
        <div className="p-3 rounded-[4px] bg-[#D68070]/10 border border-[#D68070]/25">
          <span className="text-[20px] font-bold text-[#D68070] font-mono block">{refutedCount}</span>
          <span className="text-[10px] font-mono text-[#D68070]/80 uppercase">Refuted</span>
        </div>
        <div className="p-3 rounded-[4px] bg-[#C6AC8F]/10 border border-[#C6AC8F]/25">
          <span className="text-[20px] font-bold text-[#C6AC8F] font-mono block">{uncertainCount}</span>
          <span className="text-[10px] font-mono text-[#C6AC8F]/80 uppercase">Uncertain</span>
        </div>
      </div>
    </div>
  );
}
