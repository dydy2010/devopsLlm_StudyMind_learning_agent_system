"""
Core configuration — SM-003
Owner: Robin Girardin

Loads all environment variables from .env.dev (or .env.prod) using
pydantic-settings. All other modules import `settings` from here;
none of them read os.environ directly.
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Config class that compile reading all the necessary settings
    from the environement.
    """

    model_config = SettingsConfigDict(
        env_file=".env.dev",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # LLM
    anthropic_api_key: str | None = Field(
        None,
        alias="ANTHROPIC_API_KEY",
        description="Anthropic API key (optional)",
    )
    openai_api_key: str | None = Field(
        None,
        alias="OPENAI_API_KEY",
        description="OpenAI API key (optional)",
    )
    ollama_api_key: str | None = Field(
        None,
        alias="OLLAMA_API_KEY",
        description="Ollama Cloud API key (optional)",
    )
    gemini_api_key: str | None = Field(
        None,
        alias="GEMINI_API_KEY",
        description="Google API key (optional)",
    )
    llm_model: str = Field("claude-sonnet-4-20250514", alias="LLM_MODEL")
    embedding_model: str = Field("text-embedding-3-small", alias="EMBEDDING_MODEL")

    # RAG
    chunk_size: int = Field(512, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(50, alias="CHUNK_OVERLAP")
    retriever_top_k: int = Field(5, alias="RETRIEVER_TOP_K")
    vector_store_backend: str = Field("chroma", alias="VECTOR_STORE_BACKEND")
    vector_store_path: str = Field("data/vectordb", alias="VECTOR_STORE_PATH")

    # App
    app_env: str = Field("dev", alias="APP_ENV")
    log_level: str = Field("INFO", alias="LOG_LEVEL")


settings = Settings()  # singleton; import this everywhere
