"""Canonical RAG helpers for document ingestion and retrieval.

This package is the active home for the former root-level `utils` helpers.
If StudyMind needs support for new document sources or retrieval behavior,
extend the modules in this package rather than recreating a root `utils/`
directory.
"""

from studymind.rag.chroma import collection_exists, get_or_create_collection
from studymind.rag.chunking import chunk_markdown
from studymind.rag.embeddings import embed_batch

__all__ = [
	"collection_exists",
	"get_or_create_collection",
	"chunk_markdown",
	"embed_batch",
]
