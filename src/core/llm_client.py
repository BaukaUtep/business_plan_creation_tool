import logging
import random
import re
import time

try:
    from google import genai
    from google.api_core import exceptions as gexc
except ImportError:
    genai = None
    gexc = None

from . import config
from . import llm_config

# Configure logging
logger = logging.getLogger(__name__)

_last_call_ts = 0.0


def _safe_print(msg: str):
    """Print a message, but don't fail if stdout is closed (Streamlit compatibility)."""
    try:
        print(msg)
    except (OSError, ValueError):
        pass  # stdout/stderr might be closed in Streamlit


def _extract_page_range(chunk: dict) -> str:
    meta = chunk.get("metadata", {}) or {}
    page_range = meta.get("page_range")
    if page_range:
        return page_range
    heading_path = chunk.get("heading_path", "")
    m = re.search(r"Страница\s+(\d{1,4})", heading_path)
    if m:
        return f"{m.group(1)}-{m.group(1)}"
    return "n/a"


def format_chunk_citations(chunks) -> str:
    lines = []
    for ch in chunks:
        src = ch.get("source_file", "unknown")
        page_range = _extract_page_range(ch)
        snippet = ch.get("text", "").replace("\n", " ")
        snippet = (snippet[:300] + "...") if len(snippet) > 300 else snippet
        lines.append(f"- [{src}, стр. {page_range}] {snippet}")
    return "\n".join(lines)


def _pace_calls():
    global _last_call_ts
    min_delay = max(0.0, float(config.GEMINI_MIN_DELAY_SEC))
    now = time.time()
    elapsed = now - _last_call_ts
    if elapsed < min_delay:
        time.sleep(min_delay - elapsed)
    _last_call_ts = time.time()


def _select_model_name(client) -> str:
    model_name = config.GEMINI_MODEL or "gemini-1.5-flash"
    if model_name.startswith("models/"):
        model_name = model_name.split("/", 1)[1]

    if not genai or client is None:
        return model_name

    allow_fallback = config.GEMINI_ALLOW_FALLBACK
    try:
        available = []
        for m in client.models.list():
            name = getattr(m, "name", "")
            if name.startswith("models/"):
                name = name.split("/", 1)[1]
            methods = getattr(m, "supported_generation_methods", None)
            if methods and "generateContent" not in methods:
                continue
            if name:
                available.append(name)
    except Exception:
        available = []

    if available and model_name not in available:
        if allow_fallback:
            model_name = available[0]
        else:
            raise RuntimeError(f"Configured model not available: {model_name}")

    return model_name


def _retry_delay_from_exc(exc: Exception) -> float:
    msg = str(exc)
    m = re.search(r"retry in\s+(\d+(?:\.\d+)?)s", msg)
    if m:
        return float(m.group(1))
    return 0.0


def generate_text(system_prompt: str, user_prompt: str) -> str:
    """
    Generate text using Google Gemini API.

    Raises:
        RuntimeError: If API key is not found or Gemini client is unavailable.
    """
    logger.info("Starting text generation request")
    key, source, checked = llm_config.resolve_api_key()

    if llm_config.should_debug():
        llm_config.log_api_key_debug(checked, printer=print)

    if not key:
        names = ", ".join([name for name, _ in checked])
        logger.error(f"No API key found in {names}")
        raise RuntimeError(
            f"No Gemini API key found in {names}. Set one of these environment variables."
        )

    if genai is None:
        logger.error("Gemini client not available")
        raise RuntimeError("Gemini client not available. Install google-genai package.")

    client = genai.Client(api_key=key)
    model_name = _select_model_name(client)
    logger.info(f"Using Gemini model: {model_name} (API key from {source})")
    _safe_print(f"LLM mode: gemini (API key loaded from {source})")
    _safe_print(f"LLM model: {model_name}")

    attempt = 0
    max_attempts = 8
    backoff = 2.0

    while True:
        attempt += 1
        try:
            _pace_calls()
            logger.debug(f"Sending request to Gemini (attempt {attempt}/{max_attempts})")
            config_obj = None
            if hasattr(genai, "types"):
                config_obj = genai.types.GenerateContentConfig(system_instruction=system_prompt)
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=config_obj,
            )
            result = getattr(response, "text", "") or ""
            logger.info(f"Successfully generated text ({len(result)} characters)")
            return result
        except Exception as exc:
            if gexc and isinstance(exc, gexc.ResourceExhausted):
                retry_in = _retry_delay_from_exc(exc)
                jitter = random.uniform(0.0, 1.0)
                sleep_for = max(retry_in, backoff * (2 ** (attempt - 1)) + jitter)
                if attempt >= max_attempts:
                    logger.error(f"Quota exceeded after {attempt} attempts")
                    raise RuntimeError(f"Gemini quota exceeded after {attempt} attempts.") from exc
                logger.warning(f"Quota hit, retrying in {sleep_for:.1f}s (attempt {attempt}/{max_attempts})")
                _safe_print(f"Gemini quota hit, retrying in {sleep_for:.1f}s (attempt {attempt}/{max_attempts})")
                time.sleep(sleep_for)
                continue
            logger.error(f"Generation failed: {type(exc).__name__}: {exc}")
            raise
