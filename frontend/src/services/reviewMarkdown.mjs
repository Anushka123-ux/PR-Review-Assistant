const ESCAPED_MARKDOWN_RE = /\\([\\`*_{}[\]()#+\-.!>])/g;
const EMPHASIZED_CALL_RE = /\*{1,3}([A-Za-z_][A-Za-z0-9_.]*\([^)\n]*\))\*{1,3}/g;
const INLINE_CODE_SPLIT_RE = /(`[^`]*`)/g;
const FUNCTION_CALL_RE = /(?<![\w`])([A-Za-z_][A-Za-z0-9_.]*\([^)\n]*\))(?!\w)/g;

/**
 * Normalize provider Markdown before it is displayed or copied. Escaped
 * identifiers and emphasis-wrapped calls become consistent inline code.
 */
export function normalizeReviewMarkdown(content) {
  if (typeof content !== "string") return "";

  let inFence = false;
  return content
    .split("\n")
    .map((line) => {
      if (/^\s*```/.test(line)) {
        inFence = !inFence;
        return line;
      }
      if (inFence) return line;

      const unescaped = line.replace(ESCAPED_MARKDOWN_RE, "$1");
      const unemphasized = unescaped.replace(EMPHASIZED_CALL_RE, "`$1`");
      return unemphasized
        .split(INLINE_CODE_SPLIT_RE)
        .map((part, index) => (index % 2 === 1 ? part : part.replace(FUNCTION_CALL_RE, "`$1`")))
        .join("");
    })
    .join("\n");
}
