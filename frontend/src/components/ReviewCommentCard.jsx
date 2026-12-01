import { useState } from "react";
import { normalizeReviewMarkdown } from "../services/reviewMarkdown.mjs";

function renderMarkdownContent(content) {
  if (!content || typeof content !== "string") {
    return (
      <p className="text-[14px] text-[#606060] font-mono">
        No review comment available.
      </p>
    );
  }

  const lines = content.split("\n");
  const elements = [];
  let inCodeBlock = false;
  let codeBlockLines = [];

  lines.forEach((line, index) => {
    if (line.trim().startsWith("```")) {
      if (inCodeBlock) {
        elements.push(
          <pre
            key={`code-${index}`}
            className="p-4 my-3 rounded-[2px] bg-[#000000] border border-[#202020] font-mono text-[12px] text-[#eeeeee] overflow-x-auto leading-[1.6]"
          >
            <code>{codeBlockLines.join("\n")}</code>
          </pre>,
        );
        codeBlockLines = [];
        inCodeBlock = false;
      } else {
        inCodeBlock = true;
      }
      return;
    }

    if (inCodeBlock) {
      codeBlockLines.push(line);
      return;
    }

    const trimmed = line.trim();

    if (trimmed.startsWith("### ")) {
      elements.push(
        <h3
          key={index}
          className="text-[18px] font-normal text-[#eeeeee] mt-5 mb-2 font-mono"
        >
          {trimmed.replace(/^###\s+/, "")}
        </h3>,
      );
    } else if (trimmed.startsWith("#### ")) {
      elements.push(
        <h4
          key={index}
          className="text-[14px] font-bold text-[#eeeeee] mt-4 mb-1.5 font-mono uppercase"
        >
          {trimmed.replace(/^####\s+/, "")}
        </h4>,
      );
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      elements.push(
        <li
          key={index}
          className="ml-4 list-disc text-[14px] text-[#b4b4b4] leading-[1.71] my-1 font-mono"
        >
          {formatInlineMarkdown(trimmed.replace(/^[-*]\s+/, ""))}
        </li>,
      );
    } else if (/^\d+\.\s+/.test(trimmed)) {
      elements.push(
        <li
          key={index}
          className="ml-4 list-decimal text-[14px] text-[#b4b4b4] leading-[1.71] my-1 font-mono"
        >
          {formatInlineMarkdown(trimmed.replace(/^\d+\.\s+/, ""))}
        </li>,
      );
    } else if (trimmed === "") {
      elements.push(<div key={index} className="h-2" />);
    } else {
      elements.push(
        <p
          key={index}
          className="text-[14px] text-[#b4b4b4] leading-[1.71] my-1 font-mono"
        >
          {formatInlineMarkdown(trimmed)}
        </p>,
      );
    }
  });

  return elements;
}

function formatInlineMarkdown(text) {
  if (!text) return "";
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="font-mono text-[#eeeeee] bg-[#000000] px-1.5 py-0.5 rounded-[2px] border border-[#3a3a3a] text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-bold text-[#eeeeee]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return part;
  });
}

export default function ReviewCommentCard({
  reviewComment = "",
  markdownReview = "",
  onRegenerate,
  isRegenerating = false,
  embedded = false,
}) {
  const [copied, setCopied] = useState(false);

  const source = reviewComment || markdownReview || "";
  // Extract and normalize one string so rendering and Copy Markdown agree.
  const rawComment =
    typeof source === "object" && source !== null
      ? source.markdown || ""
      : String(source || "");
  const commentText = normalizeReviewMarkdown(rawComment);

  const handleCopy = async () => {
    if (!commentText) return;
    try {
      await navigator.clipboard.writeText(commentText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error("Failed to copy review comment:", err);
    }
  };

  return (
    <div
      className={
        embedded
          ? "space-y-5"
          : "bg-[#111111] rounded-[2px] p-6 sm:p-8 border border-[#202020] space-y-5"
      }
    >
      {/* Review header & 1-click Copy Markdown ghost button */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#202020]">
        <div className="space-y-0.5">
          <h3 className="text-[18px] font-normal text-[#eeeeee] font-mono">
            AI Pull Request Review
          </h3>
          <span className="text-[12px] text-[#606060] font-mono block">
            ~/ generated from PR evidence
          </span>
        </div>

        <button
          onClick={handleCopy}
          disabled={!commentText}
          className="bg-transparent hover:border-[#d9d9d9] border border-[#3a3a3a] text-[#eeeeee] text-[14px] font-mono px-4 py-2.5 rounded-[2px] flex items-center gap-2 transition-colors cursor-pointer disabled:opacity-50"
          type="button"
        >
          <span>{copied ? "Copied ✓" : "Copy Markdown →"}</span>
        </button>
      </div>

      {/* Comment Body */}
      <div className="p-6 sm:p-8 rounded-[2px] bg-[#191919] border border-[#202020] border-l-2 border-l-[#da5c2c] max-h-[560px] overflow-y-auto">
        {renderMarkdownContent(commentText)}
      </div>

      {/* Footer Actions */}
      <div className="pt-4 border-t border-[#202020] flex flex-wrap items-center justify-between gap-4">
        <span className="text-[12px] text-[#606060] font-mono">
          Copy this review for your own GitHub comment workflow
        </span>

        <div className="flex flex-wrap items-center gap-3">
          {onRegenerate && (
            <button
              onClick={onRegenerate}
              disabled={isRegenerating}
              className="bg-transparent border border-[#3a3a3a] hover:border-[#d9d9d9] text-[#eeeeee] text-[13px] font-mono px-4 py-2 rounded-[2px] transition-colors cursor-pointer disabled:opacity-50"
              type="button"
            >
              {isRegenerating ? "Regenerating..." : "Regenerate →"}
            </button>
          )}
          <button
            disabled
            title="Not available — this app has no GitHub write authorization"
            className="bg-[#111111] text-[#606060] font-mono text-[13px] px-4 py-2 rounded-[2px] flex items-center gap-2 cursor-not-allowed border border-[#202020]"
            type="button"
          >
            <span>Post to GitHub</span>
            <span className="text-[11px] text-[#606060]">[UNAVAILABLE]</span>
          </button>
        </div>
      </div>
    </div>
  );
}
