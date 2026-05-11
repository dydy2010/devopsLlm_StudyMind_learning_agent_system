"""Unit tests for core.session_state helper methods (BDL-21).

These tests focus on the MVP session-state responsibilities:
- keep topic tracking clean and deduplicated
- keep recent chat history bounded
- gate actions based on onboarding/progress readiness
- exam registry CRUD + activity tracking + JSON round-trip
"""

from datetime import date

from studymind.core.schemas import ExamEntry, ProficiencyLevel, UserIntent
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


def test_is_ready_for_intent_check_progress_requires_initialisation_only() -> None:
    """Progress checks should work after onboarding, even with no activity yet."""
    initialised = _make_state(initialised=True)
    not_initialised = _make_state(initialised=False)

    assert initialised.is_ready_for_intent(UserIntent.CHECK_PROGRESS) is True
    assert not_initialised.is_ready_for_intent(UserIntent.CHECK_PROGRESS) is False


def test_is_ready_for_intent_unknown_string_returns_false() -> None:
    """Unknown intent strings should fail closed rather than route loosely."""
    state = _make_state()
    assert state.is_ready_for_intent("nonexistent-intent") is False


# ── exam registry ────────────────────────────────────────────────────────────


def test_add_exam_appends_and_deduplicates_by_subject() -> None:
    """Adding an exam with an existing subject (case-insensitive) replaces it."""
    state = _make_state()
    state.add_exam(ExamEntry(subject="Deep Learning", exam_date=date(2026, 6, 15), topics=["CNN"]))
    state.add_exam(ExamEntry(subject="deep learning", exam_date=date(2026, 7, 1), topics=["RNN"]))

    assert len(state.exam_registry) == 1
    assert state.exam_registry[0].exam_date == date(2026, 7, 1)
    assert state.exam_registry[0].topics == ["RNN"]


def test_remove_exam_returns_true_when_removed_false_otherwise() -> None:
    """Remove should return True if the subject existed, False if not."""
    state = _make_state()
    state.add_exam(ExamEntry(subject="MLOps", exam_date=date(2026, 6, 20)))

    assert state.remove_exam("mlops") is True
    assert state.remove_exam("nonexistent") is False
    assert state.exam_registry == []


def test_list_exams_returns_sorted_by_date() -> None:
    """list_exams returns earliest first regardless of insertion order."""
    state = _make_state()
    state.add_exam(ExamEntry(subject="Later", exam_date=date(2026, 8, 1)))
    state.add_exam(ExamEntry(subject="Earlier", exam_date=date(2026, 6, 1)))

    listed = state.list_exams()
    assert [e.subject for e in listed] == ["Earlier", "Later"]


def test_get_next_exam_skips_past_exams() -> None:
    """get_next_exam returns the earliest exam on/after the reference day."""
    state = _make_state()
    state.add_exam(ExamEntry(subject="Past", exam_date=date(2026, 1, 1)))
    state.add_exam(ExamEntry(subject="Future1", exam_date=date(2026, 6, 1)))
    state.add_exam(ExamEntry(subject="Future2", exam_date=date(2026, 7, 1)))

    next_exam = state.get_next_exam(today=date(2026, 5, 1))
    assert next_exam is not None
    assert next_exam.subject == "Future1"


def test_get_next_exam_returns_none_when_no_upcoming() -> None:
    """get_next_exam returns None when registry is empty or all past."""
    state = _make_state()
    assert state.get_next_exam(today=date(2026, 5, 1)) is None

    state.add_exam(ExamEntry(subject="Past", exam_date=date(2026, 1, 1)))
    assert state.get_next_exam(today=date(2026, 5, 1)) is None


# ── activity tracking ────────────────────────────────────────────────────────


def test_record_mcq_result_marks_activity_and_last_attempted() -> None:
    """Recording an MCQ result must update last_attempted and activity_dates."""
    state = _make_state()
    state.record_mcq_result("Autograd", correct=True)

    perf = state.performance["Autograd"]
    assert perf.attempts == 1
    assert perf.correct == 1
    assert perf.last_attempted == date.today()
    assert date.today() in state.activity_dates


def test_update_topics_covered_marks_activity() -> None:
    """Any topic engagement counts as an active day for streak tracking."""
    state = _make_state()
    state.update_topics_covered("Tensors")
    assert date.today() in state.activity_dates


def test_activity_dates_are_deduplicated() -> None:
    """Multiple activities on the same day count as one entry."""
    state = _make_state()
    state.update_topics_covered("Tensors")
    state.update_topics_covered("Autograd")
    state.record_mcq_result("Tensors", correct=True)

    assert state.activity_dates.count(date.today()) == 1


# ── JSON round-trip ──────────────────────────────────────────────────────────


def test_to_json_from_json_round_trip_preserves_new_fields() -> None:
    """Serialising and reloading must preserve exam registry, activity, last_attempted."""
    state = _make_state()
    state.add_exam(ExamEntry(subject="Finals", exam_date=date(2026, 6, 15), topics=["CNN", "RNN"]))
    state.record_mcq_result("Autograd", correct=True)
    state.record_mcq_result("Autograd", correct=False)

    raw = state.to_json()
    restored = SessionState.from_json(raw)

    assert restored.framework == state.framework
    assert restored.deadline == state.deadline
    assert len(restored.exam_registry) == 1
    assert restored.exam_registry[0].subject == "Finals"
    assert restored.exam_registry[0].topics == ["CNN", "RNN"]
    assert restored.activity_dates == state.activity_dates
    assert restored.performance["Autograd"].attempts == 2
    assert restored.performance["Autograd"].last_attempted == date.today()
