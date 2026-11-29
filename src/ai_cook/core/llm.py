"""LLM 工厂：换模型只改这里。DashScope 走 OpenAI 兼容模式。"""

from langchain_openai import ChatOpenAI

from ai_cook.core.config import Settings, get_settings


def build_chat_model(settings: Settings | None = None, *, vision: bool = False) -> ChatOpenAI:
    settings = settings or get_settings()
    return ChatOpenAI(
        model=settings.vision_model_name if vision else settings.model_name,
        api_key=settings.dashscope_api_key,
        base_url=settings.dashscope_base_url,
        temperature=settings.temperature,
    )
