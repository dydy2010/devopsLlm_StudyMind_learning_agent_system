"""
RAG pipeline integration test — SM-012
Owner: Andrin Kohler
"""

import pytest


@pytest.mark.integration
def test_ingest_and_retrieve():
    """Verify full RAG pipeline: ingestion → embedding → retrieval."""
    # TODO(Andrin): implement after ingestion + embedding are complete
    pytest.skip("Not yet implemented")
