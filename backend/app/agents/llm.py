from __future__ import annotations

from functools import lru_cache

from app.config import get_settings


@lru_cache(maxsize=1)
def get_chat_model():
    settings = get_settings()
    provider = settings.resolved_llm_provider
    if provider == "demo":
        return None
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.llm_model,
            google_api_key=settings.google_api_key,
            temperature=settings.temperature,
            max_retries=settings.llm_max_retries,
            timeout=settings.llm_timeout_seconds,
        )
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        model = settings.llm_model if not settings.llm_model.startswith("gemini-") else "gpt-4.1-mini"
        return ChatOpenAI(
            model=model,
            api_key=settings.openai_api_key,
            temperature=settings.temperature,
            max_retries=settings.llm_max_retries,
            timeout=settings.llm_timeout_seconds,
        )
    return None


def reset_chat_model_cache() -> None:
    get_chat_model.cache_clear()
