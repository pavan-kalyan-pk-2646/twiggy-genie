from __future__ import annotations

from ...config import get_settings
from .base import Provider, ProviderError
from .offline import OfflinePlanner


def make_provider() -> Provider:
    c = get_settings()
    kind = c.llm_provider.lower()
    if kind == "offline":
        return OfflinePlanner()
    if not c.llm_model:
        raise ProviderError("LLM_MODEL is not set. Set it in backend/.env, or use LLM_PROVIDER=offline.")
    if kind == "openai_compatible":
        from .openai_compatible import OpenAICompatible
        return OpenAICompatible(c.llm_model, c.llm_api_key, c.llm_base_url, c.llm_timeout_seconds, c.llm_max_wait_seconds, c.llm_backup_model)
    if kind == "anthropic":
        from .anthropic import Anthropic
        return Anthropic(c.llm_model, c.llm_api_key, c.llm_base_url, c.llm_timeout_seconds)
    raise ProviderError(f"Unknown LLM_PROVIDER '{c.llm_provider}'. Use offline, openai_compatible or anthropic.")


def describe_provider() -> dict:
    c = get_settings()
    offline = c.llm_provider.lower() == "offline"
    return {"provider": c.llm_provider, "model": None if offline else c.llm_model, "is_language_model": not offline,
            "configured": offline or bool(c.llm_model),
            "note": "Rule-based planner. It uses the real tools but understands fewer phrasings than a language model." if offline else ""}
