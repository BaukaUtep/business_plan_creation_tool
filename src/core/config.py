import os

from . import llm_config

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_ALLOW_FALLBACK = os.getenv("GEMINI_ALLOW_FALLBACK", "false").lower() in ("1", "true", "yes")
try:
    GEMINI_MIN_DELAY_SEC = float(os.getenv("GEMINI_MIN_DELAY_SEC", "3"))
except ValueError:
    GEMINI_MIN_DELAY_SEC = 3.0
OUTPUT_MODE = os.getenv("OUTPUT_MODE", "entrepreneur_kz")
