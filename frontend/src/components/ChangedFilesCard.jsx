import { useState } from "react";
import AxiomTag from "./AxiomTag";

function DiffViewer({ patch }) {
  if (!patch) {
    return (
      <div className="p-4 bg-[#000000] rounded-[2px] font-mono text-[12px] text-[#606060] border border-[#202020]">
        No text diff available (binary file, deletion, or diff omitted).
      </div>
    );
  }

  const lines = patch.split("\n");

  return (
    <div className="p-3 bg-[#000000] rounded-[2px] font-mono text-[12px] leading-[1.6] overflow-x-auto max-h-[420px] border border-[#202020]">
      {lines.map((line, idx) => {
        let lineStyle = "text-[#606060]";
        let bgStyle = "border-l-2 border-l-transparent";

        if (line.startsWith("+") && !line.startsWith("+++")) {
          lineStyle = "text-[#eeeeee]";
          bgStyle = "bg-[#191919] border-l-2 border-l-[#eeeeee]";
        } else if (line.startsWith("-") && !line.startsWith("---")) {
          lineStyle = "text-[#7e7e7e]";
          bgStyle = "bg-[#111111] border-l-2 border-l-[#3a3a3a]";
        } else if (line.startsWith("@@")) {
          lineStyle = "text-[#b4b4b4] font-bold";
          bgStyle = "bg-[#111111] border-l-2 border-l-[#505050]";
        }

        return (
          <div
            key={idx}
            className={`px-2.5 py-0.5 whitespace-pre font-mono ${lineStyle} ${bgStyle}`}
          >
            {line || " "}
          </div>
        );
      })}
    </div>
  );
}

export default function ChangedFilesCard({
  changedFiles = [],
  embedded = false,
}) {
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
      <div
        className={
          embedded
            ? ""
            : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020]"
        }
      >
        <p className="text-[13px] text-[#606060] font-mono">
          No changed files were available for this diff.
        </p>
      </div>
    );
  }

  return (
    <div
      className={
        embedded
          ? "space-y-4"
          : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-5"
      }
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#202020]">
        <h3 className="text-[14px] font-bold text-[#eeeeee] uppercase font-mono">
          Changed Files &amp; Diffs
        </h3>
        <div className="flex items-center gap-3 text-[12px] font-mono">
          <span className="text-[#606060]">
            {safeFiles.length} {safeFiles.length === 1 ? "file" : "files"}
          </span>
          <span className="text-[#3a3a3a]">|</span>
          <button
            onClick={expandAll}
            className="text-[#b4b4b4] hover:text-[#eeeeee] transition-colors cursor-pointer"
            type="button"
          >
            Expand All
          </button>
          <span className="text-[#3a3a3a]">|</span>
          <button
            onClick={collapseAll}
            className="text-[#b4b4b4] hover:text-[#eeeeee] transition-colors cursor-pointer"
            type="button"
          >
            Collapse All
          </button>
        </div>
      </div>

      <div className="space-y-3">
        {safeFiles.map((file, idx) => {
          const key = fileKey(file, idx);
          const isExpanded = !!expandedFiles[key];

          return (
            <div
              key={key}
              className="rounded-[2px] bg-[#191919] border border-[#202020] overflow-hidden"
            >
              {/* File Row Header */}
              <button
                type="button"
                onClick={() => toggleExpand(key)}
                className="w-full p-4 flex items-center justify-between gap-3 cursor-pointer hover:bg-[#111111] text-left transition-colors"
              >
                <div className="flex items-center gap-3 min-w-0 flex-1">
                  <span className="font-mono text-[12px] text-[#b4b4b4] shrink-0">
                    {isExpanded ? "[-]" : "[+]"}
                  </span>
                  <span className="font-mono text-[13px] text-[#eeeeee] truncate">
                    {file.filename}
                  </span>
                  <AxiomTag
                    label={file.status || "modified"}
                    tone="default"
                    className="hidden sm:inline-flex shrink-0"
                  />
                </div>

                <div className="flex items-center gap-2 shrink-0 font-mono text-[12px]">
                  <span className="text-[#eeeeee]">+{file.additions || 0}</span>
                  <span className="text-[#7e7e7e]">-{file.deletions || 0}</span>
                </div>
              </button>

              {/* Expanded Diff Viewer */}
              {isExpanded && (
                <div className="p-4 pt-0 border-t border-[#202020]">
                  <div className="pt-3">
                    <DiffViewer patch={file.patch} />
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
