"""Load a committed data/<topic>_chunks.json into the local ChromaDB collection.

Run this when you have NOT executed scripts/seed_db.py for this topic and you
want the Generator to work locally without standing up Firecrawl. Embeddings
are recomputed locally with nomic-embed-text — vectors are never committed.

Usage:
    python scripts/load_fixtures.py --topic numpy
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import DATA_DIR  # noqa: E402
from utils.chroma import get_or_create_collection  # noqa: E402
from utils.embeddings import embed_batch  # noqa: E402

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
