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
    <div
      className={
        embedded
          ? "space-y-6"
          : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-6"
      }
    >
      {!embedded && (
        <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
          <h2 className="text-[18px] font-normal text-[#eeeeee] font-mono uppercase">
            Summary
          </h2>
          <span className="text-[12px] font-mono text-[#606060] uppercase">
            {changeType}
          </span>
        </div>
      )}

      {/* Summary bullet points */}
      <div className="space-y-3">
        {summaryList.map((item, index) => (
          <div key={index} className="flex items-start gap-3">
            <span className="text-[#606060] font-mono text-[14px] shrink-0 select-none">
              &gt;
            </span>
            <p className="text-[14px] text-[#eeeeee] leading-[1.71] flex-1 font-mono">
              {item}
            </p>
          </div>
        ))}
      </div>

      {/* Compact metadata row */}
      <div className="pt-5 border-t border-[#202020] grid grid-cols-2 sm:grid-cols-4 gap-4 text-[13px] font-mono">
        <div className="space-y-1">
          <span className="text-[#606060] uppercase text-[12px] block">
            Change Type
          </span>
          <span className="text-[#eeeeee]">{changeType}</span>
        </div>
        <div className="space-y-1">
          <span className="text-[#606060] uppercase text-[12px] block">
            Files Changed
          </span>
          <span className="text-[#eeeeee]">{filesChanged}</span>
        </div>
        <div className="space-y-1">
          <span className="text-[#606060] uppercase text-[12px] block">
            Diff Delta
          </span>
          <span className="text-[#eeeeee]">
            <span>+{linesAdded}</span>
            <span className="text-[#606060] mx-1">/</span>
            <span className="text-[#b4b4b4]">-{linesRemoved}</span>
          </span>
        </div>
        <div className="space-y-1">
          <span className="text-[#606060] uppercase text-[12px] block">
            Est. Review
          </span>
          <span className="text-[#eeeeee]">{estimatedReviewTime}</span>
        </div>
      </div>
    </div>
  );
}
