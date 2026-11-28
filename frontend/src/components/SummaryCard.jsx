export default function SummaryCard({
  summary = [],
  changeType = "Feature",
  filesChanged = 0,
  linesAdded = 0,
  linesRemoved = 0,
  estimatedReviewTime = "5 min",
  embedded = false,
}) {
  const summaryList = Array.isArray(summary)
    ? summary
    : typeof summary === "string" && summary.trim()
    ? [summary]
    : ["No summary provided."];

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      {!embedded && (
        <div className="flex items-center justify-between pb-3.5 mb-4 border-b border-[#5E503F]/40">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              subject
            </span>
            Summary
          </h2>
          <span className="text-[12px] font-mono text-[#C6AC8F]/80 uppercase">
            {changeType}
          </span>
        </div>
      )}

      {/* Summary bullet points / paragraphs */}
      <div className="space-y-3">
        {summaryList.map((item, index) => (
          <div key={index} className="flex items-start gap-3">
            <span className="w-1.5 h-1.5 rounded-full bg-[#C6AC8F] shrink-0 mt-2"></span>
            <p className="text-[15px] text-[#EAE0D5]/90 leading-[1.65] flex-1 font-sans">{item}</p>
          </div>
        ))}
      </div>

      {/* Stat labels as clean plain text in a compact metadata row */}
      <div className="mt-6 pt-5 border-t border-[#5E503F]/40 grid grid-cols-2 sm:grid-cols-4 gap-4 text-[13px] font-mono">
        <div className="space-y-1">
          <span className="text-[#C6AC8F]/70 uppercase text-[11px] block">Change Type</span>
          <span className="text-[#EAE0D5] font-medium">{changeType}</span>
        </div>
        <div className="space-y-1">
          <span className="text-[#C6AC8F]/70 uppercase text-[11px] block">Files Changed</span>
          <span className="text-[#EAE0D5] font-medium">{filesChanged}</span>
        </div>
        <div className="space-y-1">
          <span className="text-[#C6AC8F]/70 uppercase text-[11px] block">Diff Delta</span>
          <span className="text-[#EAE0D5] font-medium">
            <span className="text-[#8CA88E]">+{linesAdded}</span>
            <span className="text-[#5E503F] mx-1">/</span>
            <span className="text-[#D68070]">-{linesRemoved}</span>
          </span>
        </div>
        <div className="space-y-1">
          <span className="text-[#C6AC8F]/70 uppercase text-[11px] block">Est. Review</span>
          <span className="text-[#EAE0D5] font-medium">{estimatedReviewTime}</span>
        </div>
      </div>
    </div>
  );
}

