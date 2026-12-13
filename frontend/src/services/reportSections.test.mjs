import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const reportPage = readFileSync(new URL("../pages/ReportPage.jsx", import.meta.url), "utf8");
const verificationCard = readFileSync(new URL("../components/VerificationSummaryCard.jsx", import.meta.url), "utf8");
const reviewCard = readFileSync(new URL("../components/ReviewCommentCard.jsx", import.meta.url), "utf8");
const testCasesCard = readFileSync(new URL("../components/TestCasesCard.jsx", import.meta.url), "utf8");
const docsPage = readFileSync(new URL("../pages/DocsPage.jsx", import.meta.url), "utf8");
const navbar = readFileSync(new URL("../components/Navbar.jsx", import.meta.url), "utf8");
const appJsx = readFileSync(new URL("../App.jsx", import.meta.url), "utf8");
const indexHtml = readFileSync(new URL("../../index.html", import.meta.url), "utf8");

test("report renders the five required workspace tabs in exact order", () => {
  const tabsMatch = reportPage.match(/const WORKSPACE_TABS = \[([\s\S]*?)\];/);
  assert.ok(tabsMatch, "WORKSPACE_TABS definition should exist in ReportPage.jsx");
  const labels = [...tabsMatch[1].matchAll(/label:\s*"([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(labels, [
    "Overview & Risks",
    "Verified Findings",
    "Changed Diffs",
    "Test Cases",
    "Markdown Export",
  ]);
  assert.match(reportPage, /activeTab === "overview"/);
  assert.match(reportPage, /activeTab === "findings"/);
  assert.match(reportPage, /activeTab === "diffs"/);
  assert.match(reportPage, /activeTab === "tests"/);
  assert.match(reportPage, /activeTab === "markdown"/);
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

test("verification status always renders metric boxes with camelCase/snake_case and finding fallbacks", () => {
  assert.equal(
    reportPage.includes("Internal verification metrics were unavailable for this report."),
    false,
  );
  assert.match(reportPage, /verificationMetrics/);
  assert.match(reportPage, /verification_metrics/);
  assert.match(reportPage, /supportedCount/);
  assert.match(reportPage, /verified_count/);
  assert.match(reportPage, /refuted_count/);
  assert.match(reportPage, /uncertain_count/);
  assert.match(reportPage, /<VerificationSummaryCard/);
  assert.match(verificationCard, /\[VERIFIED\]/);
  assert.match(verificationCard, /\[REFUTED\]/);
  assert.match(verificationCard, /\[UNCERTAIN\]/);
  assert.match(verificationCard, /totalFindings === 0/);
  assert.match(verificationCard, /"NO FINDINGS"/);
});

test("branding uses PR-Review-Assistant and removes Integrations route and nav link", () => {
  assert.match(navbar, /PR-Review-Assistant/);
  assert.match(indexHtml, /<title>PR-Review-Assistant/);
  assert.match(docsPage, /PR-Review-Assistant Architecture &amp; Usage/);
  assert.match(
    docsPage,
    /Analyzes diffs via Gemini\/Groq and runs a LangGraph iterative verification loop against live repository context to eliminate hallucinations\./,
  );
  assert.equal(/integrations/i.test(navbar), false);
  assert.equal(/integrations/i.test(appJsx), false);
});
