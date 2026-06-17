import secrets
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional


class Settings(BaseSettings):
    PROJECT_NAME: str = "RAG 智能问答系统"
    VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api"

    DATABASE_URL: str = "sqlite+aiosqlite:///./rag.db"

    SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    LLM_PROVIDER: str = "openai"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: Optional[str] = None
    LLM_API_KEY: str = ""

    EMBEDDING_PROVIDER: str = "openai"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIM: int = 1536

    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379

    RETRIEVAL_MODE: str = "similarity"
    RETRIEVAL_TOP_K: int = 5
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 100

    DESENSITIZE_ENABLED: bool = True
    DESENSITIZE_PROVIDERS: str = "openai,zhipu,dashscope,moonshot,deepseek,silicon"
    DESENSITIZE_CUSTOM_PATTERNS: str = ""

    UPLOAD_DIR: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 50

    REGISTER_ENABLED: bool = True

    @field_validator("SECRET_KEY", mode="before")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v:
            v = secrets.token_hex(32)
            print(f"[WARNING] SECRET_KEY 未设置，已自动生成（重启后失效）")
        return v

    @property
    def desensitize_provider_list(self) -> list[str]:
        return [p.strip() for p in self.DENSENSITIZE_PROVIDERS.split(",") if p.strip()]

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
