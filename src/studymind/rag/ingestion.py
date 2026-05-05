"""
Document ingestion — SM-010, SM-011
Owner: Andrin Kohler

Two responsibilities:
  1. crawl_docs()       — fetch PyTorch doc pages with crawl4ai and save as markdown
  2. ingest_documents() — load saved markdown, chunk, return list[dict] for embedding

Run as a script (`make ingest`) to execute the full pipeline:
  crawl (if data/raw/ is empty) → chunk → embed → persist
"""

import asyncio
import json
import logging
from pathlib import Path

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from transformers import AutoTokenizer

from studymind.core.config import settings
from studymind.core.exceptions import RAGError

logger = logging.getLogger(__name__)

# PyTorch docs moved to docs.pytorch.org in 2025 (pytorch.org/docs/stable redirects).
# Covers SM-010 acceptance criteria + essential intermediate topics.
PYTORCH_DOC_URLS: list[str] = [
    # --- API reference ---
    # Overview
    "https://docs.pytorch.org/docs/2.11/index.html",
    # Core tensor API
    "https://docs.pytorch.org/docs/2.11/torch.html",
    "https://docs.pytorch.org/docs/2.11/tensors.html",
    "https://docs.pytorch.org/docs/2.11/tensor_attributes.html",
    "https://docs.pytorch.org/docs/2.11/tensor_view.html",
    # Neural networks
    "https://docs.pytorch.org/docs/2.11/nn.html",
    "https://docs.pytorch.org/docs/2.11/nn.functional.html",
    # Training
    "https://docs.pytorch.org/docs/2.11/optim.html",
    "https://docs.pytorch.org/docs/2.11/autograd.html",
    "https://docs.pytorch.org/docs/2.11/amp.html",
    # Data loading
    "https://docs.pytorch.org/docs/2.11/data.html",
    # Model persistence & GPU
    "https://docs.pytorch.org/docs/2.11/checkpoint.html",
    "https://docs.pytorch.org/docs/2.11/cuda.html",
    # --- Beginner tutorials (Learn the Basics series) ---
    # Explains WHY and HOW with worked code examples — complements the API reference
    "https://docs.pytorch.org/tutorials/beginner/basics/intro.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/tensorqs_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/buildmodel_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/autogradqs_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/optimization_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/saveloadrun_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/data_tutorial.html",
    "https://docs.pytorch.org/tutorials/beginner/basics/transforms_tutorial.html",
]

# Headers used to split markdown into semantic sections before character-splitting
_HEADERS_TO_SPLIT: list[tuple[str, str]] = [
    ("#", "h1"),
    ("##", "h2"),
    ("###", "h3"),
]


def _extract_main_content(html: str) -> str:
    """
    Extract the main article body from raw HTML and return clean markdown.

    Generalizable selector cascade (tried in order, first match wins):
      article          → standard semantic element used by most documentation sites
      [role='main']    → ARIA landmark, widely used by Sphinx / ReadTheDocs
      main             → HTML5 semantic element
      .document        → Sphinx default theme
      .content/#content → common custom doc themes
      body             → fallback; strips noise elements from the whole page

    Noise elements (nav, aside, cookie banners, version selectors, heading anchors)
    are removed at the HTML level before conversion so downstream chunking sees
    only prose and code.
    """
    import html2text
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")

    # Locate the main content region using a priority cascade
    content = None
    for selector in ["article", "[role='main']", "main", ".document", ".content", "#content"]:
        content = soup.select_one(selector)
        if content:
            break
    if content is None:
        content = soup.body or soup

    # Remove noise elements in-place
    for sel in [
        "nav", "aside", "footer", "header",
        "[role='navigation']", "[role='banner']", "[role='complementary']",
        ".sidebar", ".toc", ".breadcrumb", ".sphinxsidebar",
        ".headerlink",                          # Sphinx heading permalink anchors (¶)
        "[class*='cookie']", "[id*='cookie']",
        "[class*='version-selector']", "[class*='versionpicker']",
        "script", "style",
    ]:
        for el in content.select(sel):
            el.decompose()

    h = html2text.HTML2Text()
    h.ignore_links = True    # render <a> as plain text, drop href — no URL noise
    h.ignore_images = True   # skip image markdown entirely
    h.body_width = 0         # no line-wrapping

    return h.handle(str(content)).strip()


async def crawl_docs(urls: list[str], out_dir: str) -> None:
    """
    Fetch each URL with crawl4ai and write the cleaned markdown to out_dir.
    Also writes manifest.json mapping slug → URL for metadata enrichment.

    Args:
        urls:    List of URLs to fetch.
        out_dir: Directory where .md files are written (created if absent).

    Raises:
        RAGError: If no pages were successfully crawled.
    """
    try:
        from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
    except ImportError as exc:
        raise RAGError(
            "crawl4ai is not installed. Run: pip install crawl4ai && crawl4ai-setup"
        ) from exc

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # Minimal crawl config — content extraction is handled by _extract_main_content
    crawl_config = CrawlerRunConfig(
        word_count_threshold=10,
    )

    saved = 0
    url_manifest: dict[str, str] = {}

    async with AsyncWebCrawler(verbose=False) as crawler:
        for url in urls:
            try:
                result = await crawler.arun(url=url, config=crawl_config)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to fetch %s: %s", url, exc)
                continue

            if not result.success:
                logger.warning("Crawl returned failure for %s", url)
                continue

            content = _extract_main_content(result.html)

            slug = url.rstrip("/").split("/")[-1].replace(".html", "") or "index"
            (out_path / f"{slug}.md").write_text(content, encoding="utf-8")
            url_manifest[slug] = url
            logger.info("Saved %s → %s.md", url, slug)
            saved += 1

    if saved == 0:
        raise RAGError(f"No pages were successfully crawled from {urls}")

    (out_path / "manifest.json").write_text(
        json.dumps(url_manifest, indent=2), encoding="utf-8"
    )
    logger.info("Crawled %d/%d pages → %s", saved, len(urls), out_dir)


def ingest_documents(
    source_path: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[dict]:
    """
    Load all .md files from source_path, chunk them, and return chunk dicts.

    Uses a two-stage split:
      1. MarkdownHeaderTextSplitter — splits on #/##/### boundaries so each
         chunk stays within one semantic section.
      2. RecursiveCharacterTextSplitter (token-aware) — further splits large
         sections to chunk_size *tokens* using the embedding model's own
         tokenizer, so chunks never exceed the model's 512-token limit.

    Each chunk's text is prefixed with its breadcrumb header (e.g.
    "torch.nn > Linear") so the embedding captures the subject, not just
    the body text.

    Args:
        source_path:   Directory containing .md files produced by crawl_docs().
        chunk_size:    Maximum *tokens* per chunk (default 450 leaves headroom
                       for the injected breadcrumb and [CLS]/[SEP] tokens).
        chunk_overlap: Overlap in tokens between consecutive chunks.

    Returns:
        List of dicts with 'text', and 'metadata' (source, url, section) keys.

    Raises:
        RAGError: If source_path is empty or contains no .md files.
    """
    source = Path(source_path)
    md_files = list(source.glob("*.md"))

    if not md_files:
        raise RAGError(
            f"No .md files found in '{source_path}'. Run crawl_docs() first."
        )

    # Load URL manifest written by crawl_docs()
    manifest_file = source / "manifest.json"
    url_map: dict[str, str] = (
        json.loads(manifest_file.read_text(encoding="utf-8"))
        if manifest_file.exists()
        else {}
    )

    tokenizer = AutoTokenizer.from_pretrained(settings.embedding_model)
    # Raise the warning threshold so the tokenizer does not warn when measuring
    # large sections during splitting (the final chunks are still bounded below).
    tokenizer.model_max_length = int(1e6)

    # Use add_special_tokens=False throughout so token counts reflect content
    # only — the model adds [CLS]/[SEP] itself; we only need 510 content tokens.
    def _token_len(text: str) -> int:
        return len(tokenizer.encode(text, add_special_tokens=False))

    md_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=_HEADERS_TO_SPLIT)

    chunks: list[dict] = []
    for md_file in md_files:
        text = md_file.read_text(encoding="utf-8")
        url = url_map.get(md_file.stem, "")

        # Stage 1: split on markdown headers → semantically bounded sections
        header_sections = md_splitter.split_text(text)

        for section in header_sections:
            # Build breadcrumb from header metadata e.g. "torch.nn > Linear"
            header_parts = [
                section.metadata[k]
                for k in ("h1", "h2", "h3")
                if k in section.metadata
            ]
            header = " > ".join(header_parts)

            # API reference pages use full function signatures as headers which
            # can exceed 100 tokens. Compute the body budget per section so that
            # header + "\n\n" + body never exceeds 510 content tokens.
            header_overhead = _token_len(header) + 2 if header else 0  # +2 for "\n\n"
            body_limit = max(min(chunk_size, 510 - header_overhead), 50)

            # Stage 2: split body to fit within the per-section budget
            body_splitter = RecursiveCharacterTextSplitter(
                chunk_size=body_limit,
                chunk_overlap=chunk_overlap,
                length_function=_token_len,
            )
            sub_texts = body_splitter.split_text(section.page_content)

            for sub_text in sub_texts:
                enriched = f"{header}\n\n{sub_text}" if header else sub_text
                chunks.append({
                    "text": enriched,
                    "metadata": {
                        "source": md_file.name,
                        "url": url,
                        "section": header,
                    },
                })

    logger.info(
        "Ingested %d chunks from %d files in %s", len(chunks), len(md_files), source_path
    )
    return chunks


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    from studymind.core.config import settings
    from studymind.rag.embeddings import embed_and_persist

    raw_dir = "data/raw"
    vectordb_dir = Path(settings.vector_store_path)

    # Step 1: crawl — skip if raw files already exist
    md_files = list(Path(raw_dir).glob("*.md"))
    if not md_files:
        logger.info("data/raw/ is empty — starting crawl...")
        asyncio.run(crawl_docs(PYTORCH_DOC_URLS, raw_dir))
    else:
        logger.info("data/raw/ already has %d file(s) — skipping crawl.", len(md_files))

    # Step 2: chunk + embed — skip if vector store already exists
    # To rebuild: delete data/vectordb/ and re-run `make ingest`
    if (vectordb_dir / "chroma.sqlite3").exists():
        logger.info(
            "Vector store already exists at %s — skipping embedding. "
            "Delete data/vectordb/ to force a rebuild.",
            vectordb_dir,
        )
    else:
        chunks = ingest_documents(
            raw_dir,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        embed_and_persist(chunks, settings.vector_store_path)

    logger.info("Ingestion complete. Vector store at: %s", settings.vector_store_path)
    sys.exit(0)
