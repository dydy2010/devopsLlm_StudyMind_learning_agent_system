"""Load a committed data/raw/<topic>_chunks.json into the local ChromaDB collection.

Run this when you have NOT executed studymind.cli.seed_db for this topic and you
want the Generator to work locally without standing up Firecrawl. Embeddings
are recomputed locally with nomic-embed-text — vectors are never committed.

Usage:
    PYTHONPATH=src python -m studymind.cli.load_fixtures --topic numpy
"""

import argparse
import json
import logging

from studymind.core.config import DATA_DIR
from studymind.rag.chroma import get_or_create_collection
from studymind.rag.embeddings import embed_batch

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load a chunks fixture into ChromaDB.")
    parser.add_argument("--topic", required=True, help="Topic name (e.g. numpy, pytorch)")
    args = parser.parse_args()

    fixture_path = DATA_DIR / f"{args.topic.lower()}_chunks.json"
    if not fixture_path.exists():
        raise SystemExit(f"Fixture not found: {fixture_path}")

    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    if not fixture:
        raise SystemExit(f"Fixture is empty: {fixture_path}")

    texts = [row["text"] for row in fixture]
    embeddings = embed_batch(texts)

    collection = get_or_create_collection(args.topic)
    collection.add(
        documents=texts,
        embeddings=embeddings,
        ids=[row["chunk_id"] for row in fixture],
        metadatas=[
            {k: v for k, v in row.items() if k != "text"} for row in fixture
        ],
    )
    print(f"Loaded {len(texts)} chunks into collection '{args.topic.lower()}'.")


if __name__ == "__main__":
    main()