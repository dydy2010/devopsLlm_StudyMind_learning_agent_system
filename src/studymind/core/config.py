"""
Core configuration — SM-003
Owner: Robin Girardin

Loads all environment variables from .env using
pydantic-settings. All other modules import `settings` from here;
none of them read os.environ directly.
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    anthropic_api_key: str | None = Field(None, description="Anthropic API key")
    openai_api_key: str | None = Field(None, description="OpenAI API key (optional)")
    llm_model: str = "claude-sonnet-4-20250514"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # RAG
    chunk_size: int = 450  # tokens (model max is 512; headroom for breadcrumb + special tokens)
    chunk_overlap: int = 50  # tokens
    retriever_top_k: int = 5
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_candidates: int = 20  # candidates fetched before reranking to top_k
    vector_store_backend: str = "chroma"  # "chroma" | "faiss"
    vector_store_path: str = "data/vectordb"

    # App
    app_env: str = "dev"
    log_level: str = "INFO"


settings = Settings()  # singleton; import this everywhere
