"""
Shared test fixtures.
"""

from datetime import date
from unittest.mock import MagicMock

import pytest

from studymind.core.schemas import ProficiencyLevel
from studymind.core.session_state import SessionState


@pytest.fixture
def sample_session() -> SessionState:
    state = SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date(2025, 8, 1),
    )
    return state


@pytest.fixture
def mock_llm_call(monkeypatch):
    """Replace llm_call with a mock that returns a fixed string."""
    mock = MagicMock(return_value="Mocked LLM response")
    monkeypatch.setattr("studymind.core.llm_client.llm_call", mock)
    return mock


@pytest.fixture
def mock_retrieve(monkeypatch):
    """Replace retrieve() with a mock that returns canned chunk dicts."""
    chunks = [
        {
            "text": "nn.Module is the base class for all neural network modules.",
            "source": "nn.md",
            "url": "https://docs.pytorch.org/docs/2.11/nn.html",
            "section": "torch.nn",
        },
        {
            "text": "torch.optim provides implementations of various optimisation algorithms.",
            "source": "optim.md",
            "url": "https://docs.pytorch.org/docs/2.11/optim.html",
            "section": "torch.optim",
        },
    ]
    mock = MagicMock(return_value=chunks)
    monkeypatch.setattr("studymind.rag.retriever.retrieve", mock)
    return mock
