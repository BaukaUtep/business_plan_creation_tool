import config
import llm_config

key, source, checked = llm_config.resolve_api_key()
if llm_config.should_debug():
    llm_config.log_api_key_debug(checked, printer=print)
print("Gemini API key present:", bool(key))
print("Gemini API key source:", source or "none")
print("GEMINI_MODEL:", config.GEMINI_MODEL)
