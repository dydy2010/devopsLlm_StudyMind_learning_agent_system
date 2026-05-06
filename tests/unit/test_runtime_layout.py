"""Targeted smoke checks for the migrated package layout.

These tests verify the active canonical runtime surface and the legacy backup
package structure without depending on external services.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

from studymind.cli import load_fixtures, seed_db  # noqa: E402
from studymind.rag import (  # noqa: E402
    chunk_markdown,
    collection_exists,
    embed_batch,
    get_or_create_collection,
)


def test_canonical_cli_entrypoints_exist() -> None:
    assert callable(seed_db.main)
    assert callable(load_fixtures.main)


def test_rag_package_exports_exist() -> None:
    assert callable(chunk_markdown)
    assert callable(embed_batch)
    assert callable(collection_exists)
    assert callable(get_or_create_collection)


def test_legacy_backup_modules_import() -> None:
    from back_up_original_adrin import app, config, orchestrator, state  # noqa: E402
    from back_up_original_adrin.agents import analyzer, generator, scheduler  # noqa: E402

    assert callable(app.main)
    assert hasattr(config, "llm")
    assert callable(orchestrator.run)
    assert callable(state.empty_state)
    assert callable(analyzer.analyze)
    assert callable(generator.generate)
    assert callable(scheduler.schedule)