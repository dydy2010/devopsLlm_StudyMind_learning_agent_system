"""Centralised ChromaDB collection helpers — the only path to a Collection.

Every collection access in StudyMind goes through these functions to enforce two
invariants that the rest of the codebase depends on:

1. embedding_function=None
   We always pass our own embeddings (computed by nomic-embed-text via Ollama)
   to collection.add() and collection.query(). If we let ChromaDB use its
   default embedding function (all-MiniLM-L6-v2), document and query vectors
   live in different vector spaces and retrieval returns nonsense.

2. Topic name normalisation
   Collection name is always topic.lower(), so a user typing "NumPy" hits the
   same collection as one typing "numpy".
"""

from typing import TYPE_CHECKING

from back_up_original_adrin.config import chroma_client

if TYPE_CHECKING:
    from chromadb.api.models.Collection import Collection


def get_or_create_collection(topic: str) -> "Collection":
    return chroma_client.get_or_create_collection(
        name=topic.lower(),
        embedding_function=None,
    )


def collection_exists(topic: str) -> bool:
    try:
        chroma_client.get_collection(name=topic.lower())
        return True
    except Exception:
        # ChromaDB raises InvalidCollectionException / NotFoundError when a
        # collection does not exist; the exact class path has moved between
        # 0.5.x minor versions. Catching broadly is safe here — the only
        # failure mode of get_collection() is "not found".
        return False
