"""
Vector store abstraction — SM-012
Owner: Andrin Kohler

Thin wrapper around Chroma that the retriever and embeddings modules use.
Backend is selected via settings.vector_store_backend ("chroma" | "faiss").
Currently only Chroma is implemented; FAISS can be swapped in later.
"""

import logging

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

from studymind.core.config import settings
from studymind.core.exceptions import RAGError

logger = logging.getLogger(__name__)


class VectorStore:
    """Abstraction over Chroma (and future FAISS) for the RAG pipeline."""

    def __init__(self, path: str) -> None:
        """
        Open an existing persisted vector store.

        Args:
            path: Directory path written by embed_and_persist().

        Raises:
            RAGError: If the store cannot be opened.
        """
        try:
            embeddings = HuggingFaceEmbeddings(
                model_name=settings.embedding_model,
                encode_kwargs={"normalize_embeddings": True},
            )
            self._store = Chroma(
                persist_directory=path,
                embedding_function=embeddings,
            )
            logger.info("Opened vector store at %s", path)
        except Exception as exc:
            raise RAGError(f"Could not open vector store at '{path}': {exc}") from exc

    def add(self, chunks: list[dict]) -> None:
        """
        Add new chunks to an already-open store.

        Args:
            chunks: List of {'text', 'metadata'} dicts.
        """
        try:
            docs = [
                Document(page_content=c["text"], metadata=c.get("metadata", {}))
                for c in chunks
            ]
            self._store.add_documents(docs)
        except Exception as exc:
            raise RAGError(f"Failed to add documents: {exc}") from exc

    def as_retriever(self, **kwargs):
        """Return a LangChain retriever for use with EnsembleRetriever."""
        return self._store.as_retriever(**kwargs)

    def get_all_documents(self) -> list[Document]:
        """
        Return all documents in the store (used to seed BM25Retriever).

        Returns:
            List of Document objects with page_content and metadata.
        """
        try:
            raw = self._store.get(include=["documents", "metadatas"])
            metadatas = raw.get("metadatas") or [{}] * len(raw["documents"])
            return [
                Document(page_content=text, metadata=meta or {})
                for text, meta in zip(raw["documents"], metadatas)
            ]
        except Exception as exc:
            raise RAGError(f"Failed to fetch all documents: {exc}") from exc
