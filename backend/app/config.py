import os
import re
from pathlib import Path
from dotenv import load_dotenv

# Resolve .env path relative to THIS file (backend/app/config.py -> backend/.env)
# This is robust regardless of the cwd Uvicorn is launched from.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path)

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

# Supported AI model identifiers
GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"


_SECRET_PATTERNS = (
    re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{16,}"),
    re.compile(r"gsk_[A-Za-z0-9]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-]{16,}"),
    re.compile(r"(?i)(x-goog-api-key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9_\-]{16,}"),
)


def redact_secrets(text: str) -> str:
    """Redact configured keys and common key formats from log/error strings."""
    if not text:
        return ""
    sanitized = str(text)
    for secret in (GITHUB_TOKEN, GEMINI_API_KEY, GROQ_API_KEY):
        if secret and secret in sanitized:
            sanitized = sanitized.replace(secret, "***REDACTED***")
    for pattern in _SECRET_PATTERNS:
        sanitized = pattern.sub(
            lambda match: (match.group(1) if match.lastindex else "") + "***REDACTED***",
            sanitized,
        )
    return sanitized
