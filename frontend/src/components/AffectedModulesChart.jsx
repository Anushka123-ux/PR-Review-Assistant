export default function AffectedModulesChart({ affectedModules = [], embedded = false }) {
  const modules = Array.isArray(affectedModules) ? affectedModules : [];

  const clamp = (value) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return 0;
    return Math.min(100, Math.max(0, number));
  };

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      {!embedded && (
        <div className="flex items-center justify-between pb-3.5 mb-5 border-b border-[#5E503F]/40">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              account_tree
            </span>
            Affected Modules
          </h2>
          <span className="text-[12px] font-mono text-[#C6AC8F]/80">
            {modules.length} {modules.length === 1 ? "module" : "modules"}
          </span>
        </div>
      )}

      {modules.length === 0 ? (
        <p className="text-[13px] text-[#EAE0D5]/60 font-mono">
          No module breakdown was available for this diff.
        </p>
      ) : (
        <div className="space-y-4">
          {modules.map((item, index) => {
            const percentage = clamp(item?.percentage);
            const color = item?.color || "#C6AC8F";
            return (
              <div key={`${item?.name || "module"}-${index}`} className="space-y-1.5">
                <div className="flex justify-between items-center text-[13px] font-mono">
                  <span className="text-[#EAE0D5] truncate pr-4">
                    {item?.name || "unknown"}
                    {item?.filesCount ? (
                      <span className="text-[#EAE0D5]/45 ml-2">({item.filesCount} files)</span>
                    ) : null}
                  </span>
                  <span className="text-[#C6AC8F] shrink-0 font-medium">
                    {percentage}%
                  </span>
                </div>
                <div className="w-full bg-[#0A0908] rounded-[3px] h-2 overflow-hidden border border-[#5E503F]/40">
                  <div
                    className="h-full rounded-[2px] transition-all duration-500"
                    style={{ width: `${percentage}%`, backgroundColor: color }}
                  ></div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
