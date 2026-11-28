"""LLM 工厂：换模型只改这里。"""

from langchain_openai import ChatOpenAI

from ai_cook.core.config import Settings, get_settings


def build_chat_model(settings: Settings | None = None) -> ChatOpenAI:
    settings = settings or get_settings()
    kwargs: dict[str, object] = {
        "model": settings.model_name,
        "api_key": settings.openai_api_key,
        "temperature": settings.temperature,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    return ChatOpenAI(**kwargs)
