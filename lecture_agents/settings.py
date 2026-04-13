"""Environment and default model ids for lecture agents and Gemini TTS."""

from __future__ import annotations

import os

from dotenv import load_dotenv

DEFAULT_AGENT_MODEL = "google-gla:gemini-2.5-flash"
DEFAULT_TTS_MODEL = "gemini-2.5-flash-preview-tts"


def load_env() -> None:
    load_dotenv()


def require_gemini_api_key() -> str:
    load_env()
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise RuntimeError(
            "Set GEMINI_API_KEY (or GOOGLE_API_KEY) in a .env file at the repo root, or export it."
        )
    return key


def resolve_agent_model() -> str:
    load_env()
    override = os.environ.get("LECTURE_AGENT_MODEL", "").strip()
    if override:
        return override
    require_gemini_api_key()
    return DEFAULT_AGENT_MODEL


def resolve_tts_model() -> str:
    load_env()
    return os.environ.get("LECTURE_TTS_MODEL", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
