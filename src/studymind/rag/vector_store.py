"""
Vector store abstraction — SM-012
Owner: Andrin Kohler

Abstraction over ChromaDB / FAISS. Swap backend via settings.vector_store_backend.
"""

# from studymind.core.config import settings
# from studymind.core.exceptions import RAGError


class VectorStore:
    """Abstraction over ChromaDB / FAISS. Swap backend via settings.vector_store_backend."""

    def __init__(self, path: str) -> None:
        """
        Args:
            path: Directory path for the vector store index.
        """
        # TODO(Andrin): implement backend initialisation
        raise NotImplementedError

    def add(self, chunks: list[dict]) -> None:
        """
        Add embedded chunks to the store.

        Args:
            chunks: List of dicts with 'text', 'metadata', and 'embedding'.
        """
        # TODO(Andrin): implement add
        raise NotImplementedError

    def search(self, query: str, top_k: int) -> list[str]:
        """
        Search the vector store for relevant text chunks.

        Args:
            query: The query string.
            top_k: Number of top results to return.

        Returns:
            List of relevant text chunks (strings).
        """
        # TODO(Andrin): implement similarity search
        raise NotImplementedError
