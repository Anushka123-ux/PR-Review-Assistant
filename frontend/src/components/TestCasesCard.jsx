import { useState } from "react";

function formatInlineCode(text) {
  if (!text || typeof text !== "string") return "";
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      const code = part.slice(1, -1);
      return (
        <code
          key={index}
          className="font-mono text-[#C6AC8F] bg-[#0A0908] px-1.5 py-0.5 rounded-[3px] border border-[#5E503F]/50 text-[12px]"
        >
          {code}
        </code>
      );
    }
    return part;
  });
}

function isGenericTestCase(item) {
  const isObject = typeof item === "object" && item !== null;
  const title = isObject ? String(item.title || "") : "";
  const scenario = isObject ? String(item.scenario || item.text || "") : String(item || "");
  return (
    /^(core verification|happy path verification)(?:\s|$)/i.test(title) ||
    /verify modified files in pr #/i.test(scenario)
  );
}

export default function TestCasesCard({ testCases = [], embedded = false }) {
  const safeTestCases = (Array.isArray(testCases) ? testCases : []).filter(
    (item) => !isGenericTestCase(item),
  );
  const [checkedState, setCheckedState] = useState({});

  const toggleCheck = (key) => {
    setCheckedState((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      {!embedded && (
        <div className="flex items-center justify-between pb-3.5 mb-5 border-b border-[#5E503F]/40">
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              checklist
            </span>
            Suggested Test Cases
          </h2>
          <span className="text-[12px] font-mono text-[#C6AC8F]/80">
            {safeTestCases.length} checklist items
          </span>
        </div>
      )}

      {safeTestCases.length === 0 ? (
        <p className="text-[14px] text-[#EAE0D5]/60 italic font-mono">
          No meaningful test derived from the supplied diff or repository context.
        </p>
      ) : (
        <div className="space-y-2.5">
          {safeTestCases.map((item, idx) => {
            const isObject = typeof item === "object" && item !== null;
            const testId = isObject ? item.id || `TC-${idx + 1}` : `TC-${idx + 1}`;
            const title = isObject ? item.title : null;
            const scenario = isObject ? item.scenario || item.text || "" : String(item);
            const tag = isObject ? item.tag || "Integration" : "Test";
            const outcome = isObject ? item.expectedOutcome : null;
            const isChecked = !!checkedState[testId];

            return (
              <label
                key={`${testId}-${idx}`}
                className={`p-3.5 rounded-[4px] border transition-colors cursor-pointer select-none ${
                  isChecked
                    ? "bg-[#0A0908]/30 border-[#5E503F]/30 opacity-60"
                    : "bg-[#0A0908]/60 border-[#5E503F]/45 hover:border-[#C6AC8F]/60"
                }`}
              >
                <div className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onChange={() => toggleCheck(testId)}
                    className="w-4 h-4 mt-1 rounded-[2px] border-[#5E503F] bg-[#0A0908] text-[#C6AC8F] accent-[#C6AC8F] focus:ring-0 focus:ring-offset-0 cursor-pointer shrink-0"
                  />

                  <div className="flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[11px] font-mono font-semibold px-1.5 py-0.2 rounded-[2px] bg-[#22333B] text-[#EAE0D5] border border-[#5E503F]/50">
                        {testId}
                      </span>
                      <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 rounded-[2px] text-[#C6AC8F] bg-[#C6AC8F]/10 border border-[#C6AC8F]/25 font-medium">
                        {tag}
                      </span>
                      {title && (
                        <span className={`text-[14px] font-medium text-[#EAE0D5] ${isChecked ? "line-through text-[#EAE0D5]/50" : ""}`}>
                          {title}
                        </span>
                      )}
                    </div>

                    <div className="text-[13px] text-[#EAE0D5]/85 leading-relaxed font-sans">
                      <span className="text-[#C6AC8F]/80 font-mono text-[11px] uppercase mr-1.5 font-medium">Scenario:</span>
                      <span className={isChecked ? "line-through text-[#EAE0D5]/50" : ""}>
                        {formatInlineCode(scenario)}
                      </span>
                    </div>

                    {outcome && (
                      <div className="text-[12px] text-[#8CA88E] leading-relaxed pt-0.5 flex items-start gap-1.5 font-mono">
                        <span className="material-symbols-outlined text-[14px] text-[#8CA88E] shrink-0 mt-0.5">
                          check_circle
                        </span>
                        <span>
                          <strong className="font-semibold text-[#8CA88E]">Expected: </strong>
                          {formatInlineCode(outcome)}
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              </label>
            );
          })}
        </div>
      )}
    </div>
  );
}
