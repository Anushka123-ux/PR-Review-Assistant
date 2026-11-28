import assert from "node:assert/strict";
import test from "node:test";

import { normalizeReviewMarkdown } from "./reviewMarkdown.mjs";

test("normalizes escaped and emphasized identifiers into inline code", () => {
  const input = String.raw`Replace *normalize\_class()* and *normalize\_title()* with normalize_class() and normalize_title().`;

  assert.equal(
    normalizeReviewMarkdown(input),
    "Replace `normalize_class()` and `normalize_title()` with `normalize_class()` and `normalize_title()`.",
  );
});

test("normalization is idempotent and leaves fenced code untouched", () => {
  const input = [
    "#### Recommendations",
    "- Use `normalize_class()` from `docs/api.md`.",
    "```py",
    String.raw`*normalize\_class()*`,
    "```",
  ].join("\n");
  const normalized = normalizeReviewMarkdown(input);

  assert.equal(normalizeReviewMarkdown(normalized), normalized);
  assert.match(normalized, /- Use `normalize_class\(\)` from `docs\/api\.md`\./);
  assert.match(normalized, /```py\n\*normalize\\_class\(\)\*\n```/);
});
