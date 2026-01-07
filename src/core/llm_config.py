import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

API_KEY_ENV_VARS = ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GENAI_API_KEY")


def should_debug() -> bool:
    return os.getenv("LLM_DEBUG", "").lower() in ("1", "true", "yes")


def resolve_api_key():
    checked = []
    for name in API_KEY_ENV_VARS:
        value = os.getenv(name, "")
        found = bool(value and value.strip())
        checked.append((name, found))
        if found:
            return value.strip(), name, checked
    return "", None, checked


def log_api_key_debug(checked, printer=print):
    for name, found in checked:
        printer(f"DEBUG: {name} found = {found}")
