"""
Core configuration — SM-003
Owner: Robin Girardin

Loads all environment variables from .env using
pydantic-settings. All other modules import `settings` from here;
none of them read os.environ directly.
"""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Config class that compile reading all the necessary settings
    from the environement.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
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
    # Both fields need an explicit alias because Settings.model_config sets
    # case_sensitive=True. Without the alias, the field names are matched
    # against env vars verbatim (lowercase) and `LLM_MODEL=...` / `EMBEDDING_MODEL=...`
    # in .env are silently ignored, falling back to the defaults below.
    llm_model: str = Field("gemini-2.5-flash-lite", alias="LLM_MODEL")
    embedding_model: str = Field("BAAI/bge-small-en-v1.5", alias="EMBEDDING_MODEL")

    # Which provider StudyMindLLMClient is instantiated against. The analyzer's
    # internal _llm_call() helper reads this to pick the matching API key and
    # spin up the right SDK. Adding a new provider here requires extending
    # `_API_KEY_FOR_PROVIDER` in studymind.agents.analyzer as well.
    llm_provider: Literal[
        "anthropic", "openai", "ollama-local", "ollama-cloud", "google"
    ] = Field("anthropic", alias="LLM_PROVIDER")

    chunk_size: int = Field(450, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(50, alias="CHUNK_OVERLAP")
    retriever_top_k: int = Field(3, alias="RETRIEVER_TOP_K")
    reranker_model: str = Field(
        "cross-encoder/ms-marco-MiniLM-L-6-v2", alias="RERANKER_MODEL"
    )
    reranker_candidates: int = Field(20, alias="RERANKER_CANDIDATES")
    vector_store_backend: str = Field("chroma", alias="VECTOR_STORE_BACKEND")
    vector_store_path: str = Field("data/vectordb", alias="VECTOR_STORE_PATH")

    # ── Analyzer tuning ──────────────────────────────────────────────────────
    # Cross-encoder reranker (ms-marco-MiniLM) logits are unbounded; empirically
    # scores > 0 mean relevant, scores < -5 mean unrelated. -2.0 is a conservative
    # cut-off: a query whose BEST chunk falls below this is treated as off-topic
    # and the analyzer short-circuits with an "out-of-scope" message.
    out_of_scope_score_threshold: float = Field(-2.0, alias="OUT_OF_SCOPE_SCORE_THRESHOLD")

    # Number of LLM-generated sub-queries when the user asks a broad question
    # ("explain everything about PyTorch"). Each sub-query gets its own
    # retrieve() call; results are merged with min-max normalised scores.
    analyzer_subquery_count: int = Field(4, alias="ANALYZER_SUBQUERY_COUNT")

    # Extra chunks pulled in when the resolved topic is a known weak area for
    # the learner (session.get_weak_areas()). Added on top of the normal top_k.
    analyzer_reinforcement_chunks: int = Field(2, alias="ANALYZER_REINFORCEMENT_CHUNKS")

    # Orchestrator LLM fallback for ambiguous intent classification
    orchestrator_llm_fallback: bool = Field(True, alias="ORCHESTRATOR_LLM_FALLBACK")

    # App
    app_env: str = Field("dev", alias="APP_ENV")
    log_level: str = Field("INFO", alias="LOG_LEVEL")


settings = Settings()  # singleton; import this everywhere
