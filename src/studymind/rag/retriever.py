"""
Retriever — SM-012
Owner: Andrin Kohler

Public entry point for the RAG pipeline. Called by AnalyzerAgent.
Builds a hybrid BM25 + MMR vector retriever lazily on first call.

Three-stage pipeline:
  1. Hybrid retrieval — BM25 (keyword) + MMR vector (semantic) merged with RRF,
     fetching reranker_candidates (default 20) from each.
  2. Cross-encoder reranking — scores each (query, chunk) pair together for
     10-15× better relevance ordering than cosine similarity alone.
  3. Lost-in-the-middle ordering — places the best chunks at positions 0 and -1
     so the LLM sees the most relevant context at both ends of its input window.

Returns list[dict] with 'text', 'source', 'url', 'section' keys so callers
can include citations in their responses.
"""

import logging

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

from studymind.core.config import settings
from studymind.core.exceptions import RAGError
from studymind.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)

_store: VectorStore | None = None
_bm25: BM25Retriever | None = None
_reranker = None


def _get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore(settings.vector_store_path)
    return _store


def _get_bm25() -> BM25Retriever:
    global _bm25
    if _bm25 is None:
        store = _get_store()
        all_docs = store.get_all_documents()
        if not all_docs:
            raise RAGError("Vector store is empty. Run `make ingest` to populate it.")
        _bm25 = BM25Retriever.from_documents(all_docs)
        _bm25.k = settings.reranker_candidates  # fetch enough for reranking
        logger.info("BM25 retriever ready (%d documents)", len(all_docs))
    return _bm25


def _get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(settings.reranker_model)
        logger.info("Cross-encoder reranker loaded: %s", settings.reranker_model)
    return _reranker


def _rrf_merge(lists: list[list[Document]], rrf_k: int = 60) -> list[Document]:
    """Merge ranked lists with Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    doc_map: dict[str, Document] = {}
    for ranked in lists:
        for rank, doc in enumerate(ranked):
            key = doc.page_content
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank + 1)
            doc_map[key] = doc
    return sorted(doc_map.values(), key=lambda d: scores[d.page_content], reverse=True)


def _lost_in_middle_order(docs: list[Document]) -> list[Document]:
    # Best chunks at positions 0 and -1; weakest in the middle.
    # e.g. for 5 docs ranked [0,1,2,3,4] → output positions [0,2,4,3,1]
    left = docs[::2]           # ranks 0, 2, 4, ...
    right = docs[1::2][::-1]   # ranks ..., 3, 1  (reversed)
    return left + right


def retrieve(
    query: str,
    top_k: int | None = None,
    *,
    return_scores: bool = False,
) -> list[dict]:
    """
    Retrieve the most relevant documentation chunks for a query.

    Uses a three-stage pipeline: hybrid BM25 + MMR retrieval → cross-encoder
    reranking → lost-in-the-middle ordering. Returns chunks with full metadata
    so callers can cite sources.

    Args:
        query:  The topic or question (e.g. 'PyTorch optimizers').
        top_k:  Number of chunks to return. Defaults to settings.retriever_top_k.
        return_scores:  When True, each returned dict also contains a "score" key
            with the cross-encoder reranker logit (typical range ~[-11, +11];
            > 0 means relevant). The AnalyzerAgent needs this signal to detect
            off-topic queries; legacy callers default to False to keep
            backward compatibility (the field is simply absent then).

    Returns:
        List of dicts with 'text', 'source', 'url', 'section' keys
        (and 'score' when ``return_scores=True``).

    Raises:
        RAGError: If the vector store is unreachable or the search fails.
    """
    effective_top_k = top_k if top_k is not None else settings.retriever_top_k
    candidates = settings.reranker_candidates
    try:
        store = _get_store()
        bm25 = _get_bm25()

        # Stage 1: hybrid retrieval — fetch candidates from both retrievers
        vector_retriever = store.as_retriever(
            search_type="mmr",
            search_kwargs={"k": candidates, "fetch_k": candidates * 4},
        )
        bm25_docs = bm25.invoke(query)
        vector_docs = vector_retriever.invoke(query)
        merged = _rrf_merge([bm25_docs, vector_docs])[:candidates]

        # Stage 2: cross-encoder reranking — score each (query, chunk) pair together
        reranker = _get_reranker()
        scores = reranker.predict([(query, doc.page_content) for doc in merged])
        ranked = sorted(zip(scores, merged), key=lambda x: x[0], reverse=True)[
            :effective_top_k
        ]
        top_docs = [doc for _, doc in ranked]

        # Build score lookup BEFORE lost-in-middle reordering drops the (score, doc)
        # pairing. Object identity is stable across the reorder because the helper
        # returns the same Document instances in a different order, so id(doc) is
        # a safe key. Keeping _lost_in_middle_order's signature unchanged here
        # avoids a wider refactor and preserves its single-purpose contract.
        score_by_id: dict[int, float] = {id(doc): float(s) for s, doc in ranked}

        # Stage 3: lost-in-the-middle ordering
        reordered = _lost_in_middle_order(top_docs)

        out: list[dict] = []
        for doc in reordered:
            chunk = {
                "text": doc.page_content,
                "source": doc.metadata.get("source", ""),
                "url": doc.metadata.get("url", ""),
                "section": doc.metadata.get("section", ""),
            }
            if return_scores:
                chunk["score"] = score_by_id[id(doc)]
            out.append(chunk)
        return out
    except RAGError:
        raise
    except Exception as exc:
        raise RAGError(f"Retrieval failed for query '{query}': {exc}") from exc
