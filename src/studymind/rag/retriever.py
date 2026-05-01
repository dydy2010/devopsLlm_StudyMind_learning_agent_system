"""
Retriever — SM-012
Owner: Andrin Kohler

Public API for the RAG pipeline. Called by AnalyzerAgent.
"""

# from studymind.core.config import settings
# from studymind.core.exceptions import RAGError
# from studymind.rag.vector_store import VectorStore


def retrieve(query: str, top_k: int = 5) -> list[str]:
    """
    Retrieve relevant documentation chunks for a query.

    Args:
        query: The topic or question to look up (e.g. 'PyTorch optimizers').
        top_k: Number of chunks to retrieve.

    Returns:
        A list of relevant text chunks (strings).

    Raises:
        RAGError: If the vector store is unreachable or empty.
    """
    # TODO(Andrin): implement retrieval via VectorStore
    raise NotImplementedError
