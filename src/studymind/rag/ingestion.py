"""
Document ingestion — SM-012
Owner: Andrin Kohler

Loads and chunks documents from a source path for the RAG pipeline.
"""

# from pathlib import Path
# from studymind.core.config import settings
# from studymind.core.exceptions import RAGError


def ingest_documents(source_path: str, *, chunk_size: int, chunk_overlap: int) -> list[dict]:
    """
    Load and chunk documents from source_path.

    Args:
        source_path: Directory or file path containing raw documents.
        chunk_size: Maximum tokens per chunk.
        chunk_overlap: Overlap between consecutive chunks.

    Returns:
        List of chunk dicts with 'text' and 'metadata' keys.

    Raises:
        RAGError: If source_path is empty or unreadable.
    """
    # TODO(Andrin): implement document loading and chunking
    raise NotImplementedError
