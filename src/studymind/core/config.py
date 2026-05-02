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
    )

    # LLM
    anthropic_api_key: str | None = Field(None, description="Anthropic API key (optional)")
    openai_api_key: str | None = Field(None, description="OpenAI API key (optional)")
    ollama_api_key: str | None = Field(None, description="Ollama Coud API key (optional)")
    gemini_api_key: str | None = Field(None, description="Google API key (optional)")
    llm_model: str = "claude-sonnet-4-20250514"
    embedding_model: str = "text-embedding-3-small"

    # RAG
    chunk_size: int = 512
    chunk_overlap: int = 50
    retriever_top_k: int = 5
    vector_store_backend: str = "chroma"  # "chroma" | "faiss"
    vector_store_path: str = "data/vectordb"

    # App
    app_env: str = "dev"
    log_level: str = "INFO"


settings = Settings()  # singleton; import this everywhere
