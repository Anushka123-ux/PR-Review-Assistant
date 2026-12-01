export default function AffectedModulesChart({
  affectedModules = [],
  embedded = false,
}) {
  const modules = Array.isArray(affectedModules) ? affectedModules : [];

  const clamp = (value) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return 0;
    return Math.min(100, Math.max(0, number));
  };

  return (
    <div
      className={
        embedded
          ? "space-y-4"
          : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-5"
      }
    >
      {!embedded && (
        <div className="flex items-center justify-between pb-3 border-b border-[#202020]">
          <h2 className="text-[18px] font-normal text-[#eeeeee] font-mono uppercase">
            Affected Modules
          </h2>
          <span className="text-[12px] font-mono text-[#606060]">
            {modules.length} {modules.length === 1 ? "module" : "modules"}
          </span>
        </div>
      )}

      {modules.length === 0 ? (
        <p className="text-[13px] text-[#606060] font-mono">
          No module breakdown was available for this diff.
        </p>
      ) : (
        <div className="space-y-4">
          {modules.map((item, index) => {
            const percentage = clamp(item?.percentage);
            return (
              <div
                key={`${item?.name || "module"}-${index}`}
                className="space-y-1.5"
              >
                <div className="flex justify-between items-center text-[13px] font-mono">
                  <span className="text-[#eeeeee] truncate pr-4">
                    {item?.name || "unknown"}
                    {item?.filesCount ? (
                      <span className="text-[#606060] ml-2">
                        ({item.filesCount} files)
                      </span>
                    ) : null}
                  </span>
                  <span className="text-[#b4b4b4] shrink-0">{percentage}%</span>
                </div>
                <div className="w-full bg-[#000000] rounded-[2px] h-2 overflow-hidden border border-[#202020]">
                  <div
                    className="h-full bg-[#da5c2c] rounded-[2px] transition-all duration-300"
                    style={{ width: `${percentage}%` }}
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
