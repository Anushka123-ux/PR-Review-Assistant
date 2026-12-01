import { useState } from "react";
import AxiomTag from "./AxiomTag";

function formatInlineCode(text) {
  if (!text || typeof text !== "string") return "";
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      const code = part.slice(1, -1);
      return (
        <code
          key={index}
          className="font-mono text-[#eeeeee] bg-[#000000] px-1.5 py-0.5 rounded-[2px] border border-[#3a3a3a] text-[12px]"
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
  const scenario = isObject
    ? String(item.scenario || item.text || "")
    : String(item || "");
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
            Suggested Test Cases
          </h2>
          <span className="text-[12px] font-mono text-[#606060]">
            {safeTestCases.length} checklist items
          </span>
        </div>
      )}

      {safeTestCases.length === 0 ? (
        <div className="p-6 sm:p-8 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c]">
          <p className="text-[14px] text-[#b4b4b4] font-mono">
            No meaningful test derived from the supplied diff or repository context.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {safeTestCases.map((item, idx) => {
            const isObject = typeof item === "object" && item !== null;
            const testId = isObject ? item.id || `TC-${idx + 1}` : `TC-${idx + 1}`;
            const title = isObject ? item.title : null;
            const scenario = isObject
              ? item.scenario || item.text || ""
              : String(item);
            const tag = isObject ? item.tag || "Integration" : "Test";
            const outcome = isObject ? item.expectedOutcome : null;
            const isChecked = !!checkedState[testId];

            return (
              <label
                key={`${testId}-${idx}`}
                className={`block p-6 sm:p-7 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] cursor-pointer select-none transition-colors ${
                  isChecked ? "opacity-55" : "hover:border-[#3a3a3a]"
                }`}
              >
                <div className="flex items-start gap-4">
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onChange={() => toggleCheck(testId)}
                    className="w-4 h-4 mt-1 rounded-[2px] border-[#3a3a3a] bg-[#000000] text-[#da5c2c] accent-[#da5c2c] focus:ring-0 focus:ring-offset-0 cursor-pointer shrink-0"
                  />

                  <div className="flex-1 space-y-2.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <AxiomTag label={testId} tone="verified" />
                      <AxiomTag label={tag} tone="default" />
                    </div>

                    {title && (
                      <h4
                        className={`text-[18px] font-normal text-[#eeeeee] font-mono leading-[1.4] ${
                          isChecked ? "line-through text-[#606060]" : ""
                        }`}
                      >
                        {title}
                      </h4>
                    )}

                    <div className="text-[14px] text-[#b4b4b4] leading-[1.71] font-mono">
                      <span className="text-[#606060] text-[12px] uppercase mr-2">
                        Scenario:
                      </span>
                      <span className={isChecked ? "line-through text-[#606060]" : ""}>
                        {formatInlineCode(scenario)}
                      </span>
                    </div>

                    {outcome && (
                      <div className="p-3 rounded-[2px] bg-[#111111] border border-[#202020] text-[13px] text-[#eeeeee] leading-[1.6] font-mono">
                        <span className="text-[#606060] text-[12px] uppercase mr-2">
                          Expected:
                        </span>
                        {formatInlineCode(outcome)}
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
