from langchain_openai import ChatOpenAI
from langchain_core.language_models import BaseChatModel

from app.core.config import settings


def get_llm(**kwargs) -> BaseChatModel:
    provider = kwargs.pop("provider", settings.LLM_PROVIDER)
    model = kwargs.pop("model", settings.LLM_MODEL)
    base_url = kwargs.pop("base_url", settings.LLM_BASE_URL)
    api_key = kwargs.pop("api_key", settings.LLM_API_KEY)
    streaming = kwargs.pop("streaming", True)

    if provider == "ollama":
        from langchain_community.chat_models import ChatOllama
        return ChatOllama(model=model, base_url=base_url or "http://localhost:11434")

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        streaming=streaming,
    )
