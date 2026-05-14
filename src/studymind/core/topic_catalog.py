"""
Topic catalog — SM-041 (Scheduler dependency)
Owner: Dongyuan Gao

Provides the list of framework topics the scheduler can plan study sessions for.

Two sources, in order of preference:
  1. RAG vector store — pulls unique `section` metadata from indexed chunks.
     Reflects the actual documentation the user has ingested.
  2. Hardcoded fallback — used when the vector store is empty or unavailable
     (fresh clone, no `make ingest` run yet, RAG service down).

This file has no hard dependency on AnalyzerAgent; it only reads the existing
vector store via the already-merged `VectorStore` wrapper.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# Curated MVP topic list. Used when the RAG store is empty or fails.
# Kept short and well-known so the scheduler can always produce a sensible plan.
DEFAULT_PYTORCH_TOPICS: list[str] = [
    "Tensors",
    "Tensor Operations",
    "Autograd",
    "nn.Module",
    "Building Models",
    "Optimizers",
    "Loss Functions",
    "DataLoader",
    "Datasets",
    "Training Loop",
    "CUDA / GPU",
    "Saving & Loading Models",
    "Transforms",
    "Mixed Precision (AMP)",
]


def get_framework_topics(framework: str = "pytorch") -> list[str]:
    """Return a unique, sorted list of topics for the given framework.

    Pulls from the RAG vector store first; falls back to a hardcoded list on
    any failure (missing store, empty index, import error). Always returns a
    non-empty list so the scheduler can build a plan.

    Args:
        framework: Framework name. Currently only "pytorch" is supported; other
            values still return the PyTorch fallback for MVP.

    Returns:
        Sorted list of topic names.
    """
    topics = _from_rag()
    if topics:
        logger.info("Loaded %d topics from RAG vector store", len(topics))
        return topics

    logger.warning(
        "RAG vector store empty or unavailable for '%s' — using default topic list. "
        "Run `make ingest` to populate it.",
        framework,
    )
    return list(DEFAULT_PYTORCH_TOPICS)


def _from_rag() -> list[str]:
    """Internal: try to load topics from the RAG vector store. Empty on failure."""
    try:
        from studymind.core.config import settings
        from studymind.rag.vector_store import VectorStore

        store = VectorStore(settings.vector_store_path)
        docs = store.get_all_documents()
        sections = {(d.metadata or {}).get("section", "") for d in docs}
        return sorted(s for s in sections if s)
    except Exception as exc:  # noqa: BLE001 — fallback path must never raise
        logger.debug("Could not load topics from RAG (%s)", exc)
        return []
