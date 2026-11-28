import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const reportPage = readFileSync(new URL("../pages/ReportPage.jsx", import.meta.url), "utf8");
const reviewCard = readFileSync(new URL("../components/ReviewCommentCard.jsx", import.meta.url), "utf8");
const testCasesCard = readFileSync(new URL("../components/TestCasesCard.jsx", import.meta.url), "utf8");
const docsPage = readFileSync(new URL("../pages/DocsPage.jsx", import.meta.url), "utf8");

test("report renders the eight required sections in exact order", () => {
  const titles = [...reportPage.matchAll(/title="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(titles, [
    "Pull Request Overview",
    "Summary",
    "Affected Modules",
    "Code Review Findings",
    "Potential Risks & Considerations",
    "Suggested Test Cases",
    "Verification Status",
    "AI Pull Request Review",
  ]);
});

test("review card uses the developer-facing heading and preserves actions", () => {
  assert.match(reviewCard, /AI Pull Request Review/);
  assert.equal(reviewCard.includes("reviewpulse[bot]"), false);
  assert.equal(reviewCard.includes("automated PR review"), false);
  assert.match(reviewCard, /Copy Markdown/);
  assert.match(reviewCard, /Post to GitHub/);
  assert.equal(reviewCard.includes(">Soon<"), false);
});

test("review card renders and copies the same normalized Markdown", () => {
  assert.match(reviewCard, /import \{ normalizeReviewMarkdown \}/);
  assert.match(reviewCard, /const commentText = normalizeReviewMarkdown\(rawComment\)/);
  assert.match(reviewCard, /writeText\(commentText\)/);
  assert.match(reviewCard, /renderMarkdownContent\(commentText\)/);
});

test("test case card hides generic filler and states when no test is derivable", () => {
  assert.match(testCasesCard, /function isGenericTestCase/);
  assert.match(testCasesCard, /No meaningful test derived from the supplied diff/);
});

test("docs do not claim direct GitHub posting", () => {
  assert.equal(/ready to copy or post to GitHub/i.test(docsPage), false);
});
