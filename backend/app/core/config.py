from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    PROJECT_NAME: str = "RAG 智能问答系统"
    VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api"

    DATABASE_URL: str = "sqlite+aiosqlite:///./rag.db"

    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"

    LLM_PROVIDER: str = "openai"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: Optional[str] = None
    LLM_API_KEY: str = ""

    EMBEDDING_PROVIDER: str = "openai"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIM: int = 1536

    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530

    RETRIEVAL_MODE: str = "similarity"
    RETRIEVAL_TOP_K: int = 5
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 100

    DESENSITIZE_ENABLED: bool = True
    DESENSITIZE_PROVIDERS: str = "openai,zhipu,dashscope,moonshot,deepseek,silicon"
    DESENSITIZE_CUSTOM_PATTERNS: str = ""

    UPLOAD_DIR: str = "./uploads"

    REGISTER_ENABLED: bool = True

    @property
    def desensitize_provider_list(self) -> list[str]:
        return [p.strip() for p in self.DENSENSITIZE_PROVIDERS.split(",") if p.strip()]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
