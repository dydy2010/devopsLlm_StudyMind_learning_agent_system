"""
Unit tests for core.config — SM-003
Owner: Robin Girardin
"""

from studymind.core.config import settings


def test_settings_loads():
    """Ensure the settings singleton is importable and not None."""
    # TODO(Robin): assert all required fields are present and typed correctly
    assert settings is not None
