const API_BASE_URL = (
  (import.meta.env && import.meta.env.VITE_API_BASE_URL) ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const DEFAULT_TIMEOUT_MS = 90000;
const HEALTH_TIMEOUT_MS = 5000;

function normalizeDetail(detail, depth = 0) {
  if (depth > 3) return "Unknown error";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => normalizeDetail(item, depth + 1)).join("; ");
  }
  if (detail && typeof detail === "object") {
    for (const key of ["detail", "message", "error", "msg"]) {
      if (detail[key]) return normalizeDetail(detail[key], depth + 1);
    }
    try {
      return JSON.stringify(detail);
    } catch {
      return "Unknown error";
    }
  }
  return detail ? String(detail) : "";
}

function createRequestController(externalSignal, timeoutMs) {
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort(externalSignal?.reason);
  };

  if (externalSignal?.aborted) {
    onExternalAbort();
  } else if (externalSignal) {
    externalSignal.addEventListener("abort", onExternalAbort, { once: true });
  }

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(new Error(`Request timed out after ${timeoutMs}ms`));
  }, timeoutMs);

  return {
    signal: controller.signal,
    isTimedOut: () => timedOut,
    cleanup: () => {
      clearTimeout(timer);
      externalSignal?.removeEventListener("abort", onExternalAbort);
    },
  };
}

async function readErrorDetail(response) {
  try {
    const payload = await response.json();
    const detail = normalizeDetail(payload?.detail ?? payload);
    return detail || `Server error (${response.status})`;
  } catch {
    return `Server error (${response.status})`;
  }
}

async function requestJson(path, options = {}) {
  const {
    method = "GET",
    body,
    signal: externalSignal,
    timeoutMs = DEFAULT_TIMEOUT_MS,
  } = options;

  const { signal, isTimedOut, cleanup } = createRequestController(
    externalSignal,
    timeoutMs,
  );

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: { "Content-Type": "application/json" },
      body,
      signal,
    });

    if (!response.ok) {
      throw new Error(await readErrorDetail(response));
    }

    return await response.json();
  } catch (error) {
    if (externalSignal?.aborted) {
      throw new Error("Request cancelled");
    }
    if (isTimedOut()) {
      throw new Error(
        `Request timed out after ${Math.round(timeoutMs / 1000)}s. ` +
          "Check that the backend is running and reachable.",
      );
    }
    throw error instanceof Error ? error : new Error(String(error));
  } finally {
    cleanup();
  }
}

export async function checkBackendHealth(options = {}) {
  return requestJson("/health", { ...options, timeoutMs: options.timeoutMs || HEALTH_TIMEOUT_MS });
}

export async function analyzePullRequest(prUrl, options = {}) {
  if (typeof prUrl !== "string" || !prUrl.trim()) {
    throw new Error("A GitHub pull request URL is required.");
  }

  return requestJson("/api/analyze-pr", {
    method: "POST",
    body: JSON.stringify({ url: prUrl.trim() }),
    signal: options.signal,
    timeoutMs: options.timeoutMs,
  });
}
