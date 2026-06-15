from langchain_core.embeddings import Embeddings

from app.core.config import settings


def get_embeddings(**kwargs) -> Embeddings:
    provider = kwargs.pop("provider", settings.EMBEDDING_PROVIDER)
    model = kwargs.pop("model", settings.EMBEDDING_MODEL)

    if provider == "local":
        from langchain_community.embeddings import HuggingFaceEmbeddings
        return HuggingFaceEmbeddings(model_name=model, **kwargs)

    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(
        model=model,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        **kwargs,
    )
