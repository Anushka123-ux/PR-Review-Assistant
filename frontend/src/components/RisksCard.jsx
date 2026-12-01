import AxiomTag from "./AxiomTag";

export default function RisksCard({ risks = [], embedded = false }) {
  const safeRisks = Array.isArray(risks) ? risks : [];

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
          <h2 className="text-[18px] font-normal text-[#eeeeee] uppercase font-mono">
            Potential Risks &amp; Considerations
          </h2>
          <span className="text-[12px] font-mono text-[#606060]">
            {safeRisks.length} identified
          </span>
        </div>
      )}

      {safeRisks.length === 0 ? (
        <p className="text-[13px] text-[#606060] font-mono">
          No significant risks flagged for this pull request.
        </p>
      ) : (
        <div className="space-y-3">
          {safeRisks.map((risk, idx) => {
            const category = risk.category || risk.title || "General";
            const level = (risk.level || "LOW").toUpperCase();
            const text = risk.text || (typeof risk === "string" ? risk : "");

            return (
              <div
                key={`${category}-${idx}`}
                className="p-6 sm:p-7 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] space-y-2.5"
              >
                <div className="flex flex-wrap items-center gap-2.5">
                  <AxiomTag label={level} level={level} />
                  <span className="font-bold text-[#eeeeee] text-[14px] font-mono">
                    {category}
                  </span>
                </div>
                <p className="text-[14px] text-[#b4b4b4] leading-[1.71] font-mono">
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
