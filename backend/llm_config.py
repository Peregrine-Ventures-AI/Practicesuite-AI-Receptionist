"""LLM model configuration — provider/model switchable per practice.

Both providers run through the single Emergent LLM key. The active model is
stored on practice settings.ai (llm_provider + llm_model) and falls back to
the LLM_PROVIDER / LLM_MODEL env defaults (gpt-5.2 / openai).
"""
import os

SUPPORTED_LLM_MODELS = {
    "openai": ["gpt-5.2", "gpt-5.4"],
    "anthropic": ["claude-sonnet-4-6", "claude-sonnet-5",
                  "claude-sonnet-4-5-20250929", "claude-haiku-4-5-20251001"],
}


def default_llm() -> tuple:
    return os.environ["LLM_PROVIDER"], os.environ["LLM_MODEL"]


def is_supported(provider: str, model: str) -> bool:
    return model in SUPPORTED_LLM_MODELS.get(provider, [])


async def current_llm(db, practice_id: str = None) -> tuple:
    """Resolve the active (provider, model) for a practice from settings.ai."""
    query = {"id": practice_id} if practice_id else {}
    doc = await db.practices.find_one(query, {"_id": 0, "settings.ai": 1})
    ai = (((doc or {}).get("settings") or {}).get("ai") or {})
    provider, model = ai.get("llm_provider"), ai.get("llm_model")
    if provider and model and is_supported(provider, model):
        return provider, model
    return default_llm()
