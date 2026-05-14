"""Unit tests for core.topic_catalog.

Covers both paths:
- RAG store available with section metadata -> topics returned from it
- RAG store unavailable / empty -> hardcoded fallback used

Uses sys.modules injection instead of pytest patch() so we don't need to
install the full langchain stack just to run these unit tests. The catalog
imports VectorStore lazily inside _from_rag(), so injecting a fake module
into sys.modules before the call is enough.
"""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

from studymind.core.topic_catalog import DEFAULT_PYTORCH_TOPICS, get_framework_topics


def _doc(section: str) -> SimpleNamespace:
    """Minimal stand-in for langchain Document — only metadata is read."""
    return SimpleNamespace(metadata={"section": section})


def _inject_fake_vector_store(monkeypatch, fake_store: object) -> None:
    """Replace the studymind.rag.vector_store module with a fake.

    The catalog does `from studymind.rag.vector_store import VectorStore`
    inside _from_rag(); we put a fake module in sys.modules so that import
    succeeds and resolves to a controllable VectorStore.
    """
    fake_module = ModuleType("studymind.rag.vector_store")
    fake_module.VectorStore = MagicMock(return_value=fake_store)
    monkeypatch.setitem(sys.modules, "studymind.rag.vector_store", fake_module)


def test_get_framework_topics_returns_sorted_unique_sections_from_rag(monkeypatch) -> None:
    """Topics should come from the vector store's section metadata, de-duped + sorted."""
    fake_store = MagicMock()
    fake_store.get_all_documents.return_value = [
        _doc("torch.nn"),
        _doc("torch.nn"),  # duplicate
        _doc("torch.optim"),
        _doc(""),          # empty section, must be filtered
    ]
    _inject_fake_vector_store(monkeypatch, fake_store)

    topics = get_framework_topics("pytorch")

    assert topics == ["torch.nn", "torch.optim"]


def test_get_framework_topics_falls_back_when_rag_empty(monkeypatch) -> None:
    """An empty vector store must fall back to DEFAULT_PYTORCH_TOPICS."""
    fake_store = MagicMock()
    fake_store.get_all_documents.return_value = []
    _inject_fake_vector_store(monkeypatch, fake_store)

    topics = get_framework_topics("pytorch")

    assert topics == list(DEFAULT_PYTORCH_TOPICS)


def test_get_framework_topics_falls_back_when_rag_raises(monkeypatch) -> None:
    """Any exception in the RAG path must be swallowed and the fallback used."""
    fake_module = ModuleType("studymind.rag.vector_store")
    fake_module.VectorStore = MagicMock(side_effect=RuntimeError("store down"))
    monkeypatch.setitem(sys.modules, "studymind.rag.vector_store", fake_module)

    topics = get_framework_topics("pytorch")

    assert topics == list(DEFAULT_PYTORCH_TOPICS)


def test_get_framework_topics_always_non_empty() -> None:
    """The scheduler depends on this list being non-empty in all conditions."""
    topics = get_framework_topics()
    assert len(topics) > 0
