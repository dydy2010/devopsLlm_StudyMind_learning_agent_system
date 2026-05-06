"""Smoke test for the Orchestrator routing loop.

Mocks the LLM so the test does not require Ollama or any network. Verifies that
the Orchestrator parses a JSON action, returns a non-empty string, and appends
both user and assistant messages to history.

Follow-up tests to implement (one file per agent):

    Analyzer
        - early return when collection_exists(topic) is True
        - DuckDuckGo fallback when topic not in KNOWN_DOCS
        - failure path when DuckDuckGo returns nothing

    Scheduler
        - plan written into state["plan"] on valid JSON response
        - JSON parse failure stored as {"raw": ...} without raising

    Generator
        - ChromaDB query uses query_embeddings (NOT query_texts)
        - prompt varies by state["study_type"]
        - graceful response when state["topic"] is empty

    Orchestrator
        - schedule action writes topic + deadline into State before agent call
        - analyze action sets plan_approved=True
        - unknown action degrades to a reply without raising
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from studymind.agents import orchestrator  # noqa: E402
from studymind.core.state import empty_state  # noqa: E402


def test_run_smoke() -> None:
    fake_completion = MagicMock()
    fake_completion.choices = [
        MagicMock(message=MagicMock(content='{"action": "reply", "message": "Hi!"}'))
    ]

    with patch("studymind.agents.orchestrator.llm") as mock_llm:
        mock_llm.chat.completions.create.return_value = fake_completion
        state = empty_state()
        response = orchestrator.run("I want to learn numpy", state)

    assert isinstance(response, str)
    assert len(response) > 0
    assert len(state["history"]) == 2
    assert state["history"][0]["role"] == "user"
    assert state["history"][1]["role"] == "assistant"
    assert state["history"][1]["content"] == "Hi!"
