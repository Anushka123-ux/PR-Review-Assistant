import assert from "node:assert/strict";
import test from "node:test";

import { analyzePullRequest, checkBackendHealth } from "./api.js";

const PR_URL = "https://github.com/owner/repo/pull/42";

function jsonResponse(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => payload,
  };
}

test("analyzePullRequest sends the URL and forwards an abort signal", async () => {
  const originalFetch = global.fetch;
  let sentBody;
  let sentSignal;

  global.fetch = async (url, options) => {
    assert.match(url, /\/api\/analyze-pr$/);
    sentBody = JSON.parse(options.body);
    sentSignal = options.signal;
    return jsonResponse({ verificationStatus: "complete" });
  };

  try {
    const controller = new AbortController();
    const result = await analyzePullRequest(PR_URL, { signal: controller.signal });

    assert.equal(result.verificationStatus, "complete");
    assert.deepEqual(sentBody, { url: PR_URL });
    assert.ok(sentSignal instanceof AbortSignal);
    assert.notEqual(sentSignal, controller.signal);
  } finally {
    global.fetch = originalFetch;
  }
});

test("analyzePullRequest normalizes FastAPI detail objects", async () => {
  const originalFetch = global.fetch;
  global.fetch = async () => jsonResponse({ detail: { message: "GitHub rate limit exceeded" } }, 429);

  try {
    await assert.rejects(
      analyzePullRequest(PR_URL),
      /GitHub rate limit exceeded/,
    );
  } finally {
    global.fetch = originalFetch;
  }
});

test("checkBackendHealth surfaces a non-OK status", async () => {
  const originalFetch = global.fetch;
  global.fetch = async () => jsonResponse({ detail: "unhealthy" }, 503);

  try {
    await assert.rejects(checkBackendHealth(), /unhealthy/);
  } finally {
    global.fetch = originalFetch;
  }
});

test("analyzePullRequest reports an externally cancelled request", async () => {
  const originalFetch = global.fetch;
  global.fetch = async (_url, options) =>
    new Promise((_resolve, reject) => {
      options.signal.addEventListener("abort", () => {
        const error = new Error("Aborted");
        error.name = "AbortError";
        reject(error);
      });
    });

  try {
    const controller = new AbortController();
    const pending = analyzePullRequest(PR_URL, { signal: controller.signal });
    controller.abort();
    await assert.rejects(pending, /Request cancelled/);
  } finally {
    global.fetch = originalFetch;
  }
});

test("analyzePullRequest times out instead of hanging forever", async () => {
  const originalFetch = global.fetch;
  global.fetch = async (_url, options) =>
    new Promise((_resolve, reject) => {
      options.signal.addEventListener("abort", () => {
        const error = new Error("Aborted");
        error.name = "AbortError";
        reject(error);
      });
    });

  try {
    await assert.rejects(
      analyzePullRequest(PR_URL, { timeoutMs: 25 }),
      /Request timed out/,
    );
  } finally {
    global.fetch = originalFetch;
  }
});
