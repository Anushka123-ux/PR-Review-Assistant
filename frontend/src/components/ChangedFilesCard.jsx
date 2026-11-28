import { useState } from "react";

function DiffViewer({ patch }) {
  if (!patch) {
    return (
      <div className="p-3 bg-[#0A0908] rounded-[4px] font-mono text-[12px] text-[#EAE0D5]/50 italic border border-[#5E503F]/30">
        No text diff available (binary file, deletion, or diff omitted).
      </div>
    );
  }

  const lines = patch.split("\n");

  return (
    <div className="p-2.5 bg-[#0A0908] rounded-[4px] font-mono text-[12px] leading-relaxed overflow-x-auto max-h-[360px] border border-[#5E503F]/40">
      {lines.map((line, idx) => {
        let lineStyle = "text-[#EAE0D5]/70";
        let bgStyle = "";

        if (line.startsWith("+") && !line.startsWith("+++")) {
          lineStyle = "text-[#8CA88E]";
          bgStyle = "bg-[#8CA88E]/10";
        } else if (line.startsWith("-") && !line.startsWith("---")) {
          lineStyle = "text-[#D68070]";
          bgStyle = "bg-[#A34836]/15";
        } else if (line.startsWith("@@")) {
          lineStyle = "text-[#C6AC8F] font-semibold";
          bgStyle = "bg-[#C6AC8F]/5";
        }

        return (
          <div key={idx} className={`px-2 py-0.5 whitespace-pre font-mono ${lineStyle} ${bgStyle}`}>
            {line || " "}
          </div>
        );
      })}
    </div>
  );
}

export default function ChangedFilesCard({ changedFiles = [], embedded = false }) {
  const [expandedFiles, setExpandedFiles] = useState({});
  const safeFiles = Array.isArray(changedFiles) ? changedFiles : [];
  const fileKey = (file, idx) => file?.filename || `file-${idx}`;

  const toggleExpand = (key) => {
    setExpandedFiles((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  const expandAll = () => {
    const all = {};
    safeFiles.forEach((file, idx) => {
      all[fileKey(file, idx)] = true;
    });
    setExpandedFiles(all);
  };

  const collapseAll = () => {
    setExpandedFiles({});
  };

  if (safeFiles.length === 0) {
    return (
      <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
        <p className="text-[13px] text-[#EAE0D5]/60 font-mono">
          No changed files were available for this diff.
        </p>
      </div>
    );
  }

  return (
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#5E503F]/50"}>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3.5 mb-5 border-b border-[#5E503F]/40">
        {embedded ? (
          <h3 className="text-[13px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[17px]">
              data_object
            </span>
            Changed Files &amp; Diffs
          </h3>
        ) : (
          <h2 className="text-[15px] font-semibold text-[#EAE0D5] tracking-wide uppercase font-mono flex items-center gap-2">
            <span className="material-symbols-outlined text-[#C6AC8F] text-[18px]">
              data_object
            </span>
            Changed Files &amp; Diffs
          </h2>
        )}
        <div className="flex items-center gap-3">
          <span className="text-[12px] font-mono text-[#C6AC8F]/80">
            {safeFiles.length} {safeFiles.length === 1 ? "file" : "files"}
          </span>
          <span className="text-[#5E503F] text-[12px]">|</span>
          <button
            onClick={expandAll}
            className="text-[12px] font-mono text-[#EAE0D5]/70 hover:text-[#C6AC8F] transition-colors cursor-pointer"
            type="button"
          >
            Expand All
          </button>
          <span className="text-[#5E503F] text-[12px]">|</span>
          <button
            onClick={collapseAll}
            className="text-[12px] font-mono text-[#EAE0D5]/70 hover:text-[#C6AC8F] transition-colors cursor-pointer"
            type="button"
          >
            Collapse All
          </button>
        </div>
      </div>

      <div className="space-y-2.5">
        {safeFiles.map((file, idx) => {
          const key = fileKey(file, idx);
          const isExpanded = !!expandedFiles[key];

          return (
            <div
              key={key}
              className="rounded-[4px] bg-[#0A0908]/60 border border-[#5E503F]/40 overflow-hidden transition-colors"
            >
              {/* File Row Header */}
              <div
                onClick={() => toggleExpand(key)}
                className="p-3 flex items-center justify-between gap-3 cursor-pointer hover:bg-[#22333B]/60 select-none transition-colors"
              >
                <div className="flex items-center gap-2.5 min-w-0 flex-1">
                  <span className="material-symbols-outlined text-[16px] text-[#C6AC8F] shrink-0 transition-transform">
                    {isExpanded ? "expand_more" : "chevron_right"}
                  </span>
                  <span className="font-mono text-[13px] text-[#EAE0D5] truncate">
                    {file.filename}
                  </span>
                  <span className="hidden sm:inline-block px-1.5 py-0.2 rounded-[2px] text-[10px] font-mono uppercase bg-[#22333B] text-[#C6AC8F] border border-[#5E503F]/50 shrink-0">
                    {file.status || "modified"}
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0 font-mono text-[12px]">
                  <span className="text-[#8CA88E] font-medium">
                    +{file.additions || 0}
                  </span>
                  <span className="text-[#D68070] font-medium">
                    -{file.deletions || 0}
                  </span>
                </div>
              </div>

              {/* Expanded Diff Viewer */}
              {isExpanded && (
                <div className="p-2.5 pt-0 border-t border-[#5E503F]/30">
                  <DiffViewer patch={file.patch} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

