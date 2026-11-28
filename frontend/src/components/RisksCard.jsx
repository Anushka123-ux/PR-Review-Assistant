export default function RisksCard({ risks = [], embedded = false }) {
  const safeRisks = Array.isArray(risks) ? risks : [];

  const getLevelBadgeClass = (level) => {
    switch (String(level).toUpperCase()) {
      case "CRITICAL":
      case "HIGH":
        return "text-[#D68070] bg-[#A34836]/20 border-[#A34836]/40";
      case "MEDIUM":
        return "text-[#C6AC8F] bg-[#C6AC8F]/15 border-[#C6AC8F]/35";
      case "LOW":
      default:
        return "text-[#EAE0D5]/80 bg-[#5E503F]/25 border-[#5E503F]/50";
    }
  };

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      {!embedded && (
        <div className="flex items-center justify-between pb-3.5 mb-5 border-b border-[#5E503F]/40">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              warning
            </span>
            Potential Risks &amp; Considerations
          </h2>
          <span className="text-[12px] font-mono text-[#C6AC8F]/80">
            {safeRisks.length} identified
          </span>
        </div>
      )}

      {safeRisks.length === 0 ? (
        <p className="text-[14px] text-[#EAE0D5]/60 italic font-mono">No significant risks flagged for this pull request.</p>
      ) : (
        <div className="space-y-3">
          {safeRisks.map((risk, idx) => {
            const category = risk.category || risk.title || "General";
            const level = (risk.level || "LOW").toUpperCase();
            const text = risk.text || (typeof risk === "string" ? risk : "");
            const badgeClass = risk.badgeColor || getLevelBadgeClass(level);

            return (
              <div
                key={`${category}-${idx}`}
                className="p-3.5 rounded-[4px] bg-[#0A0908]/50 border border-[#5E503F]/40 flex flex-col sm:flex-row sm:items-start gap-3 transition-colors hover:border-[#5E503F]/80"
              >
                <div className="flex items-center gap-2 shrink-0">
                  <span
                    className={`inline-block px-2 py-0.5 rounded-[2px] text-[10px] font-mono uppercase font-semibold border ${badgeClass}`}
                  >
                    {level}
                  </span>
                  <span className="font-semibold text-[#EAE0D5] text-[14px] font-mono">
                    {category}:
                  </span>
                </div>
                <p className="text-[14px] text-[#EAE0D5]/90 leading-[1.6] flex-1 font-sans">
                  {text}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

