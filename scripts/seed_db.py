"""Seed a topic's ChromaDB collection by running the full Analyzer pipeline.

ONE teammate runs this per topic. It crawls the docs with Firecrawl, chunks/
embeds the content, writes the vector store under chroma_db/, and exports
data/<topic>_chunks.json. The fixture file should be committed so other
teammates can run scripts/load_fixtures.py instead of repeating the crawl.

Usage:
    python scripts/seed_db.py --topic numpy
"""

import argparse
import logging
import sys
from pathlib import Path

# Allow `python scripts/seed_db.py` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.analyzer import analyze  # noqa: E402
from state import empty_state  # noqa: E402

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the ChromaDB index for one topic.")
    parser.add_argument("--topic", required=True, help="Topic name (e.g. numpy, pytorch)")
    args = parser.parse_args()

    result = analyze(args.topic, empty_state())
    print(result)


if __name__ == "__main__":
    main()
