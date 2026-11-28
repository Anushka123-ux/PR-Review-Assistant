import { useState } from "react";
import { normalizeReviewMarkdown } from "../services/reviewMarkdown.mjs";

function renderMarkdownContent(content) {
  if (!content || typeof content !== "string") {
    return <p className="text-[14px] text-[#EAE0D5]/60 italic font-mono">No review comment available.</p>;
  }

  const lines = content.split("\n");
  const elements = [];
  let inCodeBlock = false;
  let codeBlockLines = [];

  lines.forEach((line, index) => {
    if (line.trim().startsWith("```")) {
      if (inCodeBlock) {
        // Close code block
        elements.push(
          <pre
            key={`code-${index}`}
            className="p-3 my-2.5 rounded-[4px] bg-[#0A0908] border border-[#5E503F]/50 font-mono text-[12px] text-[#C6AC8F] overflow-x-auto leading-relaxed"
          >
            <code>{codeBlockLines.join("\n")}</code>
          </pre>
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
        <h3 key={index} className="text-[16px] font-semibold text-[#EAE0D5] mt-4 mb-2 font-mono">
          {trimmed.replace(/^###\s+/, "")}
        </h3>
      );
    } else if (trimmed.startsWith("#### ")) {
      elements.push(
        <h4 key={index} className="text-[14px] font-medium text-[#C6AC8F] mt-3 mb-1.5 font-mono">
          {trimmed.replace(/^####\s+/, "")}
        </h4>
      );
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      elements.push(
        <li key={index} className="ml-4 list-disc text-[14px] text-[#EAE0D5]/90 leading-[1.65] my-1 font-sans">
          {formatInlineMarkdown(trimmed.replace(/^[-*]\s+/, ""))}
        </li>
      );
    } else if (/^\d+\.\s+/.test(trimmed)) {
      elements.push(
        <li key={index} className="ml-4 list-decimal text-[14px] text-[#EAE0D5]/90 leading-[1.65] my-1 font-sans">
          {formatInlineMarkdown(trimmed.replace(/^\d+\.\s+/, ""))}
        </li>
      );
    } else if (trimmed === "") {
      elements.push(<div key={index} className="h-2" />);
    } else {
      elements.push(
        <p key={index} className="text-[14px] text-[#EAE0D5]/90 leading-[1.65] my-1 font-sans">
          {formatInlineMarkdown(trimmed)}
        </p>
      );
    }
  });

  return elements;
}

function formatInlineMarkdown(text) {
  if (!text) return "";
  // Handle bold **text** and inline `code`
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="font-mono text-[#C6AC8F] bg-[#0A0908] px-1.5 py-0.5 rounded-[3px] border border-[#5E503F]/50 text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-[#EAE0D5]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return part;
  });
}

export default function ReviewCommentCard({
  reviewComment = "",
  onRegenerate,
  isRegenerating = false,
  embedded = false,
}) {
  const [copied, setCopied] = useState(false);

  // Extract and normalize one string so rendering and Copy Markdown agree.
  const rawComment =
    typeof reviewComment === "object" && reviewComment !== null
      ? reviewComment.markdown || ""
      : String(reviewComment || "");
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
    <div className={embedded ? "" : "bg-[#22333B] rounded-[6px] p-6 sm:p-7 border border-[#C6AC8F]/40"}>
      {/* Review actions */}
      <div className="flex items-center justify-between pb-4 border-b border-[#5E503F]/40">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-[4px] bg-[#0A0908] border border-[#5E503F]/60 flex items-center justify-center text-[#C6AC8F]">
            <span className="material-symbols-outlined text-[16px]">
              terminal
            </span>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-[14px] font-mono font-semibold text-[#EAE0D5]">
                AI Pull Request Review
              </h3>
              <span className="text-[11px] text-[#C6AC8F]/70 font-mono">
                / generated from PR evidence
              </span>
            </div>
          </div>
        </div>
        <button
          onClick={handleCopy}
          disabled={!commentText}
          className="bg-[#0A0908] hover:bg-[#0A0908]/80 border border-[#5E503F]/60 hover:border-[#C6AC8F]/70 text-[#EAE0D5] text-[12px] font-mono px-3 py-1.5 rounded-[4px] flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
          type="button"
        >
          <span className="material-symbols-outlined text-[15px] text-[#C6AC8F]">
            {copied ? "check" : "content_copy"}
          </span>
          <span>{copied ? "Copied" : "Copy Markdown"}</span>
        </button>
      </div>

      {/* Comment Body Styled like GitHub PR Comment */}
      <div className="mt-5 p-5 rounded-[4px] bg-[#0A0908]/70 border border-[#5E503F]/40 max-h-[500px] overflow-y-auto">
        {renderMarkdownContent(commentText)}
      </div>

      {/* Actions beneath comment */}
      <div className="mt-5 pt-4 border-t border-[#5E503F]/30 flex flex-wrap items-center justify-between gap-4">
        <span className="text-[12px] text-[#C6AC8F]/75 font-mono flex items-center gap-1.5">
          <span className="material-symbols-outlined text-[#C6AC8F] text-[15px]">
            description
          </span>
          Copy this review for your own GitHub comment workflow
        </span>
        <div className="flex items-center gap-3">
          {onRegenerate && (
            <button
              onClick={onRegenerate}
              disabled={isRegenerating}
              className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] text-[12px] font-mono px-3 py-1.5 transition-colors cursor-pointer disabled:opacity-50 flex items-center gap-1.5 border border-[#5E503F]/50 rounded-[4px] bg-[#0A0908]/40"
              type="button"
            >
              <span className={`material-symbols-outlined text-[15px] ${isRegenerating ? "animate-spin" : ""}`}>
                refresh
              </span>
              <span>{isRegenerating ? "Regenerating..." : "Regenerate"}</span>
            </button>
          )}
          <button
            disabled
            title="Not available — this app has no GitHub write authorization"
            className="bg-[#22333B] text-[#EAE0D5]/40 font-mono text-[12px] px-3 py-1.5 rounded-[4px] flex items-center gap-1.5 cursor-not-allowed border border-[#5E503F]/30"
            type="button"
          >
            <span className="material-symbols-outlined text-[15px]">send</span>
            <span>Post to GitHub</span>
            <span className="text-[10px] font-mono px-1 py-0.2 rounded bg-[#0A0908] ml-1 border border-[#5E503F]/40">Unavailable</span>
          </button>
        </div>
      </div>
    </div>
  );
}

