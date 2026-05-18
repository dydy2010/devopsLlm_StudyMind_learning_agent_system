"""
Embedding generation — SM-012
Owner: Andrin Kohler

Embeds document chunks with a local sentence-transformers model and
persists the resulting Chroma collection to disk.
"""

import logging
import shutil
from pathlib import Path

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

from studymind.core.config import settings
from studymind.core.exceptions import RAGError

logger = logging.getLogger(__name__)

_embeddings: HuggingFaceEmbeddings | None = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Return a cached HuggingFaceEmbeddings instance (loaded once per process)."""
    global _embeddings
    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            encode_kwargs={"normalize_embeddings": True},
        )
        logger.info("Embedding model loaded: %s", settings.embedding_model)
    return _embeddings


def _make_embeddings() -> HuggingFaceEmbeddings:
    return get_embeddings()


def embed_and_persist(chunks: list[dict], store_path: str) -> None:
    """
    Embed chunks with the configured local model and persist to a Chroma store.

    Wipes store_path before writing so re-runs always produce a clean index
    (no duplicate documents from repeated ingestion).

    Args:
        chunks:     Output of ingest_documents() — list of {'text', 'metadata'} dicts.
        store_path: Directory where the Chroma collection is written.

    Raises:
        RAGError: On embedding or persistence failure.
    """
    if not chunks:
        raise RAGError("embed_and_persist() received an empty chunk list.")

    try:
        store = Path(store_path)
        if store.exists():
            shutil.rmtree(store)
            logger.info("Cleared existing vector store at %s", store_path)
        store.mkdir(parents=True, exist_ok=True)

        docs = [
            Document(page_content=c["text"], metadata=c.get("metadata", {}))
            for c in chunks
        ]
        embeddings = _make_embeddings()

        Chroma.from_documents(
            documents=docs,
            embedding=embeddings,
            persist_directory=store_path,
        )
        logger.info("Embedded %d chunks → %s", len(chunks), store_path)
    except Exception as exc:
        raise RAGError(f"Embedding / persistence failed: {exc}") from exc
