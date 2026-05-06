"""Seed a topic's ChromaDB collection by running the full Analyzer pipeline.

ONE teammate runs this per topic. It crawls the docs with Firecrawl, chunks/
embeds the content, writes the vector store under data/vectordb/, and exports
data/raw/<topic>_chunks.json. The fixture file should be committed so other
teammates can run studymind.cli.load_fixtures instead of repeating the crawl.

Usage:
    PYTHONPATH=src python -m studymind.cli.seed_db --topic numpy
"""

import argparse
import logging

from studymind.agents.analyzer import analyze
from studymind.core.state import empty_state

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the ChromaDB index for one topic.")
    parser.add_argument("--topic", required=True, help="Topic name (e.g. numpy, pytorch)")
    args = parser.parse_args()

    result = analyze(args.topic, empty_state())
    print(result)


if __name__ == "__main__":
    main()