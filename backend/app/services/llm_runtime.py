"""Bounded, shared LLM provider calls.

This module keeps provider access predictable:
  - SDK retry loops are disabled; only application-level bounded retries run
  - Retry-After / retryDelay values are honored up to a fixed maximum
  - exhausted quota errors stop immediately instead of retrying
  - provider fallback remains Groq -> Gemini for analysis and verification
  - explicit timeouts and small backoffs are used for temporary errors

No new provider or database is introduced.
"""

import asyncio
import json
import logging
import re
from typing import Any, Callable, Optional

import httpx

from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
    redact_secrets,
)

logger = logging.getLogger("pr-assistant.llm")

LLM_TIMEOUT_SECONDS = 12.0
LLM_MAX_ATTEMPTS = 2
GEMINI_SDK_MAX_ATTEMPTS = 2
LLM_BACKOFF_BASE_SECONDS = 0.5
LLM_MAX_BACKOFF_SECONDS = 2.0
MAX_RATE_LIMIT_WAIT_SECONDS = 15.0

GROQ_MAX_OUTPUT_TOKENS = 3000
FINDINGS_MAX_OUTPUT_TOKENS = 3000
# Reasoning models spend output tokens on hidden reasoning before emitting the
# JSON verdict. 350 tokens produced empty output; 2048 tokens fixed that but
# reserved too much TPM (the live Groq 429 requested 2881 tokens). 1024 keeps
# reasoning headroom while roughly halving the reservation per verification.
VERIFICATION_MAX_OUTPUT_TOKENS = 1024

MAX_DIFF_CHARS = 24000
MAX_PROMPT_CHARS = 30000
MAX_ANALYSIS_DIFF_CHARS = 12000
MAX_CONTEXT_CHARS = 12000

RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
TEMPORARY_STATUS = {429, 503}
EXHAUSTED_QUOTA_MARKERS = (
    "resource_exhausted",
    "resource exhausted",
    "quota exceeded",
    "quota exhausted",
    "exceeded your current quota",
    "out of quota",
    "requests per day",
    "daily quota",
    "monthly quota",
    "free tier",
)

RETRY_DELAY_PATTERNS = (
    r"retry[-_ ]?after\D{0,40}?(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|sec(?:onds?)?|m|minutes?)?\b",
    r"retry(?:Delay|delay)\D{0,40}?(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|sec(?:onds?)?|m|minutes?)?\b",
    r"(?:try again in|retry in|wait)\D{0,40}?(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|sec(?:onds?)?|m|minutes?)?\b",
    r"approximately\s+(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|sec(?:onds?)?|m|minutes?)?\b",
)


def truncate(text: Any, max_chars: int) -> str:
    """Truncate untrusted text without raising on null/unexpected values."""
    value = "" if text is None else str(text)
    if len(value) <= max_chars:
        return value
    return value[:max_chars] + f"\n... [truncated to {max_chars} characters]"


def _balanced_json_at(text: str, start: int) -> Optional[tuple[int, Any]]:
    """Return ``(end_index, value)`` for one balanced JSON value at ``start``."""
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_string = False
    escaped = False

    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                try:
                    return index + 1, json.loads(text[start:index + 1])
                except (json.JSONDecodeError, TypeError):
                    return None
    return None


def extract_json(text: Any) -> Optional[Any]:
    """Parse JSON from an LLM response, including fenced or surrounded JSON.

    The balanced scan considers both objects and arrays at every unquoted
    opener. Choosing the earliest valid candidate preserves the full bare
    array when prose precedes it (for example, ``Here are findings: [...]``)
    instead of returning only the first object inside that array.
    """
    if not text:
        return None

    cleaned = str(text).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        pass

    # If the response contains a fenced JSON block after prose, try each
    # fenced block before scanning the raw surrounding text.
    for match in re.finditer(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE):
        fenced = match.group(1).strip()
        if not fenced:
            continue
        try:
            return json.loads(fenced)
        except (json.JSONDecodeError, TypeError):
            pass

    candidates: list[tuple[int, int, Any]] = []
    in_string = False
    escaped = False
    for index, char in enumerate(cleaned):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            parsed = _balanced_json_at(cleaned, index)
            if parsed is not None:
                end, value = parsed
                candidates.append((index, end, value))

    if not candidates:
        return None

    # Earliest starts win; for candidates starting together, prefer the one
    # that consumes the most input (the outer container rather than a child).
    candidates.sort(key=lambda candidate: (candidate[0], -(candidate[1] - candidate[0])))
    return candidates[0][2]


async def _backoff(attempt: int) -> None:
    delay = min(LLM_BACKOFF_BASE_SECONDS * (2 ** attempt), LLM_MAX_BACKOFF_SECONDS)
    await _wait_before_retry(delay)


async def _wait_before_retry(seconds: float) -> None:
    """Single awaited sleep hook so tests can verify honored delays."""
    await asyncio.sleep(max(0.0, seconds))


def _parse_delay_seconds(value: Any) -> Optional[float]:
    """Parse numeric seconds or a provider retryDelay value without leaking input."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    for pattern in RETRY_DELAY_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        amount = float(match.group(1))
        unit = (match.group(2) or "s").lower()
        if unit.startswith("ms"):
            return amount / 1000.0
        if unit.startswith("m"):
            return amount * 60.0
        return amount

    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return float(text)
    return None


def _response_text(response: Any) -> str:
    """Return redacted body text plus parsed error details for classification."""
    raw = getattr(response, "text", "") or ""
    try:
        data = response.json()
    except Exception:
        return redact_secrets(str(raw))[:500]

    combined = f"{raw} {data}" if raw else str(data)
    return redact_secrets(combined)[:500]


def _response_retry_delay(response: Any) -> Optional[float]:
    headers = getattr(response, "headers", None) or {}
    if hasattr(headers, "get"):
        header_value = headers.get("retry-after") or headers.get("Retry-After")
        delay = _parse_delay_seconds(header_value)
        if delay is not None:
            return delay
    return _parse_delay_seconds(_response_text(response))


def _exception_retry_delay(exc: BaseException) -> Optional[float]:
    response = getattr(exc, "response", None)
    delay = _response_retry_delay(response) if response is not None else None
    if delay is not None:
        return delay
    return _parse_delay_seconds(redact_secrets(str(exc))[:500])


def _is_exhausted_quota(text: Any) -> bool:
    lowered = str(text or "").lower()
    return any(marker in lowered for marker in EXHAUSTED_QUOTA_MARKERS)


def _http_status(text: Any) -> Optional[int]:
    match = re.search(r"\b([45]\d{2})\b", str(text or ""))
    return int(match.group(1)) if match else None


def _wait_for_rate_limit(delay: Optional[float], attempt: int, provider: str) -> None:
    """Choose a bounded retry wait and report it without logging secrets."""
    wait = delay if delay is not None else min(
        LLM_BACKOFF_BASE_SECONDS * (2 ** attempt), LLM_MAX_BACKOFF_SECONDS
    )
    wait = min(max(wait, LLM_BACKOFF_BASE_SECONDS), MAX_RATE_LIMIT_WAIT_SECONDS)
    logger.warning(
        "%s requested a retry wait; honoring %.1fs before attempt %s",
        provider,
        wait,
        attempt + 2,
    )


async def call_groq_rest(
    system_prompt: str,
    user_prompt: str,
    parse_fn: Callable[[str], Optional[Any]],
    max_tokens: int = GROQ_MAX_OUTPUT_TOKENS,
) -> Optional[Any]:
    """Call Groq's REST endpoint with bounded, rate-limit-aware retries."""
    if not GROQ_API_KEY:
        return None

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "reasoning_effort": "low",
    }

    for attempt in range(LLM_MAX_ATTEMPTS):
        try:
            async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
                response = await client.post(url, json=payload, headers=headers)

            if response.status_code == 200:
                content = response.json()["choices"][0]["message"]["content"]
                parsed = parse_fn(content)
                if parsed is None:
                    logger.warning("Groq response was not usable; no identical retry will be made")
                return parsed

            error_text = _response_text(response)
            if response.status_code == 429:
                if _is_exhausted_quota(error_text):
                    logger.warning("Groq quota is exhausted; stopping retries")
                    return None
                delay = _response_retry_delay(response)
                if delay is not None and delay > MAX_RATE_LIMIT_WAIT_SECONDS:
                    logger.warning(
                        "Groq retry wait %.1fs exceeds the %.1fs bound; stopping retries",
                        delay,
                        MAX_RATE_LIMIT_WAIT_SECONDS,
                    )
                    return None
                if attempt + 1 < LLM_MAX_ATTEMPTS:
                    _wait_for_rate_limit(delay, attempt, "Groq")
                    await _wait_before_retry(
                        delay if delay is not None else LLM_BACKOFF_BASE_SECONDS
                    )
                    continue

            if response.status_code in RETRYABLE_STATUS and attempt + 1 < LLM_MAX_ATTEMPTS:
                logger.warning(
                    "Groq returned retryable status %s (attempt %s/%s)",
                    response.status_code, attempt + 1, LLM_MAX_ATTEMPTS,
                )
                await _backoff(attempt)
                continue

            logger.warning(
                "Groq returned status %s: %s",
                response.status_code, error_text[:300],
            )
            return None
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt + 1 < LLM_MAX_ATTEMPTS:
                logger.warning("Groq transport error, retrying once: %s", redact_secrets(str(exc))[:300])
                await _backoff(attempt)
                continue
            logger.warning("Groq transport error: %s", redact_secrets(str(exc))[:300])
            return None
        except Exception as exc:
            logger.warning("Groq call failed: %s", redact_secrets(str(exc))[:300])
            return None

    return None


async def call_langchain_groq(
    system_prompt: str,
    user_prompt: str,
    parse_fn: Callable[[str], Optional[Any]],
    max_tokens: int = FINDINGS_MAX_OUTPUT_TOKENS,
) -> Optional[Any]:
    """Call ChatGroq with SDK retries disabled and bounded app-level retries."""
    if not GROQ_API_KEY:
        return None

    for attempt in range(LLM_MAX_ATTEMPTS):
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_groq import ChatGroq

            llm = ChatGroq(
                model=GROQ_MODEL,
                temperature=0.1,
                api_key=GROQ_API_KEY,
                timeout=LLM_TIMEOUT_SECONDS,
                max_retries=0,
                max_tokens=max_tokens,
                reasoning_effort="low",
            )
            response = await asyncio.wait_for(
                llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt),
                ]),
                timeout=LLM_TIMEOUT_SECONDS + 2,
            )
            content = getattr(response, "content", "")
            parsed = parse_fn(content)
            if parsed is not None:
                return parsed

            # A reasoning model can return HTTP 200 with empty content when the
            # output cap is exhausted. Log the signal without logging prompt/keys.
            metadata = getattr(response, "response_metadata", None) or {}
            usage = metadata.get("token_usage") or {} if isinstance(metadata, dict) else {}
            details = usage.get("completion_tokens_details") or {}
            reasoning_tokens = details.get("reasoning_tokens") if isinstance(details, dict) else None
            logger.warning(
                "LangChain Groq returned no usable JSON (content_chars=%s, finish_reason=%s, "
                "completion_tokens=%s, reasoning_tokens=%s)",
                len(str(content or "")),
                metadata.get("finish_reason") if isinstance(metadata, dict) else None,
                usage.get("completion_tokens") if isinstance(usage, dict) else None,
                reasoning_tokens,
            )
            return None
        except asyncio.TimeoutError:
            logger.warning("LangChain Groq call timed out after %ss", LLM_TIMEOUT_SECONDS + 2)
            return None
        except Exception as exc:
            error_text = redact_secrets(str(exc))[:300]
            status = _http_status(error_text)
            if _is_exhausted_quota(error_text):
                logger.warning("LangChain Groq quota is exhausted; stopping retries")
                return None
            delay = _exception_retry_delay(exc)
            if delay is not None and delay > MAX_RATE_LIMIT_WAIT_SECONDS:
                logger.warning("LangChain Groq retry wait is too long; stopping retries")
                return None
            if status in TEMPORARY_STATUS and attempt + 1 < LLM_MAX_ATTEMPTS:
                _wait_for_rate_limit(delay, attempt, "LangChain Groq")
                await _wait_before_retry(
                    delay if delay is not None else LLM_BACKOFF_BASE_SECONDS
                )
                continue
            logger.warning("LangChain Groq call failed: %s", error_text)
            return None

    return None


def _build_gemini_client() -> Any:
    """Create a Gemini client with the SDK retry loop explicitly disabled."""
    from google import genai

    client_kwargs: dict[str, Any] = {"api_key": GEMINI_API_KEY}
    try:
        from google.genai import types

        client_kwargs["http_options"] = types.HttpOptions(
            timeout=int(LLM_TIMEOUT_SECONDS * 1000),
            retryOptions=types.HttpRetryOptions(attempts=1),
        )
    except Exception as exc:
        # The SDK version may not expose retry options; application-level
        # bounded retries still apply.
        logger.warning(
            "Gemini SDK retry options unavailable: %s",
            redact_secrets(str(exc))[:200],
        )
    return genai.Client(**client_kwargs)


async def call_gemini(
    system_prompt: str,
    user_prompt: str,
    parse_fn: Callable[[str], Optional[Any]],
    max_tokens: Optional[int] = None,
) -> Optional[Any]:
    """Try bounded Gemini SDK attempts, then a bounded REST fallback."""
    if not GEMINI_API_KEY:
        return None

    config_kwargs: dict[str, Any] = {
        "response_mime_type": "application/json",
        "system_instruction": system_prompt,
    }
    if max_tokens:
        config_kwargs["max_output_tokens"] = max_tokens

    try:
        from google.genai import types

        sdk_config: Any = types.GenerateContentConfig(**config_kwargs)
    except Exception:
        sdk_config = config_kwargs

    try:
        client = _build_gemini_client()
    except Exception as exc:
        logger.warning("Gemini client initialization failed: %s", redact_secrets(str(exc))[:300])
        client = None

    # SDK attempts. The synchronous SDK runs off the event loop; SDK-internal
    # retries are disabled so these are the only SDK requests.
    if client is not None:
        for attempt in range(GEMINI_SDK_MAX_ATTEMPTS):
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=GEMINI_MODEL,
                        contents=user_prompt,
                        config=sdk_config,
                    ),
                    timeout=LLM_TIMEOUT_SECONDS,
                )
                text = getattr(response, "text", None)
                if text:
                    parsed = parse_fn(text)
                    if parsed is not None:
                        logger.info("Gemini SDK returned a usable response")
                        return parsed

                candidates = getattr(response, "candidates", None) or []
                candidate = candidates[0] if candidates else None
                usage = getattr(response, "usage_metadata", None)
                logger.warning(
                    "Gemini SDK response was not usable (content_chars=%s, finish_reason=%s, "
                    "output_tokens=%s, thought_tokens=%s, raw_preview=%r); trying REST fallback",
                    len(str(text or "")),
                    getattr(candidate, "finish_reason", None),
                    getattr(usage, "total_output_tokens", None),
                    getattr(usage, "thoughts_token_count", None),
                    redact_secrets(str(text or ""))[:600],
                )
                break
            except asyncio.TimeoutError:
                logger.warning("Gemini SDK call timed out after %ss", LLM_TIMEOUT_SECONDS)
                break
            except Exception as exc:
                error_text = redact_secrets(str(exc))[:300]
                if _is_exhausted_quota(error_text):
                    logger.warning("Gemini SDK quota is exhausted; stopping retries and REST fallback")
                    return None
                status = _http_status(error_text)
                delay = _exception_retry_delay(exc)
                if delay is not None and delay > MAX_RATE_LIMIT_WAIT_SECONDS:
                    logger.warning("Gemini SDK retry wait is too long; stopping retries")
                    return None
                if status in TEMPORARY_STATUS and attempt + 1 < GEMINI_SDK_MAX_ATTEMPTS:
                    _wait_for_rate_limit(delay, attempt, "Gemini SDK")
                    await _wait_before_retry(
                        delay if delay is not None else LLM_BACKOFF_BASE_SECONDS
                    )
                    continue
                logger.warning("Gemini SDK call failed: %s", error_text)
                break

    # REST fallback, including the case where the SDK returned unusable text.
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json",
    }
    generation_config: dict[str, Any] = {"responseMimeType": "application/json"}
    if max_tokens:
        generation_config["maxOutputTokens"] = max_tokens
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
        "generationConfig": generation_config,
    }

    for attempt in range(LLM_MAX_ATTEMPTS):
        try:
            async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
                response = await client.post(url, json=payload, headers=headers)

            if response.status_code == 200:
                data = response.json()
                candidates = data.get("candidates") or []
                candidate = candidates[0] if candidates else {}
                parts = (candidate.get("content") or {}).get("parts") or []
                text = parts[0].get("text") if parts else None
                parsed = parse_fn(text) if text else None
                if parsed is not None:
                    logger.info("Gemini REST returned a usable response")
                    return parsed
                usage = data.get("usageMetadata") or {}
                logger.warning(
                    "Gemini REST response was not usable (content_chars=%s, finish_reason=%s, "
                    "output_tokens=%s, thought_tokens=%s, raw_preview=%r)",
                    len(str(text or "")),
                    candidate.get("finishReason"),
                    usage.get("candidatesTokenCount"),
                    usage.get("thoughtsTokenCount"),
                    redact_secrets(str(text or ""))[:600],
                )
                return None

            error_text = _response_text(response)
            if response.status_code == 429:
                if _is_exhausted_quota(error_text):
                    logger.warning("Gemini REST quota is exhausted; stopping retries")
                    return None
                delay = _response_retry_delay(response)
                if delay is not None and delay > MAX_RATE_LIMIT_WAIT_SECONDS:
                    logger.warning(
                        "Gemini REST retry wait %.1fs exceeds the %.1fs bound; stopping retries",
                        delay, MAX_RATE_LIMIT_WAIT_SECONDS,
                    )
                    return None
                if attempt + 1 < LLM_MAX_ATTEMPTS:
                    _wait_for_rate_limit(delay, attempt, "Gemini REST")
                    await _wait_before_retry(
                        delay if delay is not None else LLM_BACKOFF_BASE_SECONDS
                    )
                    continue

            if response.status_code in RETRYABLE_STATUS and attempt + 1 < LLM_MAX_ATTEMPTS:
                logger.warning(
                    "Gemini REST returned retryable status %s (attempt %s/%s)",
                    response.status_code, attempt + 1, LLM_MAX_ATTEMPTS,
                )
                await _backoff(attempt)
                continue

            logger.warning(
                "Gemini REST returned status %s: %s",
                response.status_code, error_text[:300],
            )
            return None
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt + 1 < LLM_MAX_ATTEMPTS:
                logger.warning("Gemini REST transport error, retrying once: %s", redact_secrets(str(exc))[:300])
                await _backoff(attempt)
                continue
            logger.warning("Gemini REST transport error: %s", redact_secrets(str(exc))[:300])
            return None
        except Exception as exc:
            logger.warning("Gemini REST call failed: %s", redact_secrets(str(exc))[:300])
            return None

    return None
