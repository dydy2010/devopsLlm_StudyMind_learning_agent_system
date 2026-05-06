"""Analyzer agent — builds the per-topic vector index that powers retrieval.

Pipeline:
    1. Skip if a ChromaDB collection for this topic already exists.
    2. Resolve the docs URL: KNOWN_DOCS first, then DuckDuckGo as a fallback.
    3. Crawl the docs site with Firecrawl (synchronous, returns markdown per page).
    4. Chunk each page's markdown via utils.chunking.chunk_markdown.
    5. Embed all chunks in batches via utils.embeddings.embed_batch.
    6. Store vectors + raw text + metadata in ChromaDB under collection = topic.lower().
    7. Export raw chunks (no vectors) to data/<topic>_chunks.json so other
       teammates can rebuild their local ChromaDB without running Firecrawl.
"""

import json
import logging
import os

from back_up_original_adrin.config import DATA_DIR, FIRECRAWL_API_KEY, FIRECRAWL_API_URL
from back_up_original_adrin.state import State
from back_up_original_adrin.utils.chroma import collection_exists, get_or_create_collection
from back_up_original_adrin.utils.chunking import chunk_markdown
from back_up_original_adrin.utils.embeddings import embed_batch

logger = logging.getLogger(__name__)


KNOWN_DOCS: dict[str, str] = {
    "numpy": "https://numpy.org/doc/stable/",
    "pytorch": "https://pytorch.org/docs/stable/",
    "pandas": "https://pandas.pydata.org/docs/",
    # Extend by adding {"<topic_lowercase>": "<official docs root URL>"}
}


def _resolve_docs_url(topic: str) -> str | None:
    from duckduckgo_search import DDGS

    url = KNOWN_DOCS.get(topic.lower())
    if url:
        return url

    # TODO: add domain validation — verify the returned URL is on a trusted
    # official docs domain (e.g. *.python.org, *.readthedocs.io, vendor TLDs)
    # before crawling. Otherwise we may index spammy SEO pages.
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(f"{topic} official documentation", max_results=3))
    except Exception:
        logger.exception("DuckDuckGo search failed for topic=%s", topic)
        return None

    if not results:
        return None
    return results[0].get("href")


def analyze(topic: str, state: State) -> str:
    from firecrawl import FirecrawlApp

    if collection_exists(topic):
        return f"{topic} docs already indexed."

    url = _resolve_docs_url(topic)
    if url is None:
        return (
            f"Could not auto-discover docs for {topic}. "
            "Please paste the documentation URL."
        )

    logger.info("Crawling %s for topic=%s", url, topic)
    app = FirecrawlApp(api_url=FIRECRAWL_API_URL, api_key=FIRECRAWL_API_KEY)

    # TODO: tune limit per topic — large libraries (PyTorch) may need 100+,
    # smaller ones <20. Fixed at 50 for the MVP.
    result = app.crawl_url(
        url,
        params={"limit": 50, "scrapeOptions": {"formats": ["markdown"]}},
    )
    pages = result.get("data", []) if isinstance(result, dict) else []
    if not pages:
        return f"Crawl returned no pages for {topic} ({url})."

    chunks: list[str] = []
    metadatas: list[dict] = []
    for page in pages:
        markdown = page.get("markdown", "") or ""
        source_url = (page.get("metadata") or {}).get("sourceURL", url)
        for piece in chunk_markdown(markdown):
            metadatas.append(
                {
                    "topic": topic.lower(),
                    "source_url": source_url,
                    "chunk_id": f"{topic.lower()}_{len(chunks):04d}",
                }
            )
            chunks.append(piece)

    if not chunks:
        return f"Crawl produced no chunks for {topic}."

    embeddings = embed_batch(chunks)

    collection = get_or_create_collection(topic)
    collection.add(
        documents=chunks,
        embeddings=embeddings,
        ids=[m["chunk_id"] for m in metadatas],
        metadatas=metadatas,
    )

    os.makedirs(DATA_DIR, exist_ok=True)
    fixture_path = DATA_DIR / f"{topic.lower()}_chunks.json"
    fixture = [{**meta, "text": text} for meta, text in zip(metadatas, chunks)]
    fixture_path.write_text(json.dumps(fixture, indent=2), encoding="utf-8")

    return f"Indexed {len(pages)} pages, {len(chunks)} chunks for {topic}."
