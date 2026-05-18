import pytest
from unittest.mock import AsyncMock, MagicMock

from studymind.core.schemas import OrchestratorResponse, ProficiencyLevel, UserIntent
from studymind.core.session_state import SessionState
from studymind.frontend.renderers import render_unknown


@pytest.fixture
def mock_chainlit_message(monkeypatch):
    """Replace chainlit.Message to avoid Chainlit context initialization."""
    sent_contents = []

    def fake_init(self, *args, **kwargs):
        self.content = kwargs.get("content", "")
        self.id = "fake-id"

    async def fake_send(self):
        sent_contents.append(self.content)

    fake_cls = type("FakeMessage", (), {"__init__": fake_init, "send": fake_send})
    monkeypatch.setattr("chainlit.Message", fake_cls)
    return sent_contents


@pytest.mark.asyncio
async def test_render_unknown_sends_message(mock_chainlit_message):
    resp = OrchestratorResponse(intent=UserIntent.UNKNOWN, message="Hello")
    await render_unknown(resp)
    assert mock_chainlit_message == ["Hello"]


def test_session_json_roundtrip():
    from datetime import date

    s = SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.INTERMEDIATE,
        deadline=date(2026, 7, 1),
    )
    s.topics_covered = ["Tensors", "Autograd"]
    s.record_mcq_result("Tensors", correct=True)
    raw = s.to_json()
    restored = SessionState.from_json(raw)
    assert restored.framework == "PyTorch"
    assert restored.deadline == date(2026, 7, 1)
    assert restored.topics_covered == ["Tensors", "Autograd"]
    assert restored.performance["Tensors"].correct == 1
