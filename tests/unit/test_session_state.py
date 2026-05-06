"""Unit tests for core.session_state helper methods (BDL-21).

These tests focus on the MVP session-state responsibilities:
- keep topic tracking clean and deduplicated
- keep recent chat history bounded
- gate actions based on onboarding/progress readiness
"""

from datetime import date

from studymind.core.schemas import ProficiencyLevel, UserIntent
from studymind.core.session_state import SessionState


def _make_state(initialised: bool = True) -> SessionState:
    """Create a small reusable session fixture for intent/readiness tests."""
    return SessionState(
        framework="PyTorch" if initialised else "",
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date(2026, 6, 1) if initialised else None,
    )


def test_update_topics_covered_deduplicates_case_insensitively() -> None:
    """A topic should only be stored once, even with case differences."""
    state = _make_state()
    state.update_topics_covered("DataLoader")
    state.update_topics_covered("dataloader")
    state.update_topics_covered("  ")

    assert state.topics_covered == ["DataLoader"]


def test_add_conversation_turn_trims_to_max_turns() -> None:
    """Conversation history should keep only the most recent N turns."""
    state = _make_state()

    state.add_conversation_turn("u1", "a1", UserIntent.GET_OVERVIEW, max_turns=1)
    state.add_conversation_turn("u2", "a2", UserIntent.SCHEDULE_SESSION, max_turns=1)

    assert len(state.conversation_history) == 2
    assert state.conversation_history[0]["content"] == "u2"
    assert state.conversation_history[1]["content"] == "a2"
    assert state.conversation_history[1]["intent"] == UserIntent.SCHEDULE_SESSION.value


def test_is_ready_for_intent_requires_initialisation_for_schedule() -> None:
    """Scheduling is blocked until the basic onboarding fields are present."""
    initialised = _make_state(initialised=True)
    not_initialised = _make_state(initialised=False)

    assert initialised.is_ready_for_intent(UserIntent.SCHEDULE_SESSION) is True
    assert not_initialised.is_ready_for_intent(UserIntent.SCHEDULE_SESSION) is False


def test_is_ready_for_intent_check_progress_requires_activity() -> None:
    """Progress checks need both onboarding data and some recorded activity."""
    state = _make_state(initialised=True)

    assert state.is_ready_for_intent(UserIntent.CHECK_PROGRESS) is False

    state.update_topics_covered("autograd")
    assert state.is_ready_for_intent(UserIntent.CHECK_PROGRESS) is True


def test_is_ready_for_intent_unknown_string_returns_false() -> None:
    """Unknown intent strings should fail closed rather than route loosely."""
    state = _make_state()
    assert state.is_ready_for_intent("nonexistent-intent") is False
