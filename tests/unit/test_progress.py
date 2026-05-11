"""Unit tests for core.progress.

Covers:
- completion percentage from topics_covered / total_topics
- strong/weak area classification (requires >=2 attempts in both directions)
- streak: walking back from today with one-day grace period
- recommendation: branches for each user state
- markdown rendering on populated and empty reports
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from studymind.core.progress import (
    _compute_streak,
    _progress_bar,
    build_report,
    format_report_as_markdown,
)
from studymind.core.schemas import ExamEntry, ProficiencyLevel
from studymind.core.session_state import SessionState


# ── fixtures ─────────────────────────────────────────────────────────────────


def _inject_fake_rag(monkeypatch, topics: list[str]) -> None:
    fake_store = MagicMock()
    fake_store.get_all_documents.return_value = [
        SimpleNamespace(metadata={"section": t}) for t in topics
    ]
    fake_module = ModuleType("studymind.rag.vector_store")
    fake_module.VectorStore = MagicMock(return_value=fake_store)
    monkeypatch.setitem(sys.modules, "studymind.rag.vector_store", fake_module)


@pytest.fixture
def rag_with_10_topics(monkeypatch) -> None:
    """Inject a deterministic 10-topic RAG store for predictable percentages."""
    _inject_fake_rag(
        monkeypatch,
        [f"Topic{i:02d}" for i in range(10)],
    )


def _make_session() -> SessionState:
    return SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date.today() + timedelta(days=14),
    )


# ── completion percentage ────────────────────────────────────────────────────


def test_completion_percentage_is_topics_covered_over_total(rag_with_10_topics) -> None:
    """A user with 4 of 10 topics covered should be at 40%."""
    session = _make_session()
    for i in range(4):
        session.update_topics_covered(f"Topic{i:02d}")

    report = build_report(session)

    assert report.total_topics == 10
    assert report.topics_covered == 4
    assert report.completion_percentage == 40.0


def test_completion_percentage_handles_zero_total(monkeypatch) -> None:
    """Empty topic catalogue must not raise ZeroDivisionError."""
    _inject_fake_rag(monkeypatch, [])
    # Also remove fallback to ensure 0 total — but our fallback always returns
    # DEFAULT_PYTORCH_TOPICS. Patch get_framework_topics directly.
    monkeypatch.setattr(
        "studymind.core.progress.get_framework_topics",
        lambda framework="pytorch": [],
    )
    session = _make_session()

    report = build_report(session)

    assert report.total_topics == 0
    assert report.completion_percentage == 0.0


# ── strong / weak classification ─────────────────────────────────────────────


def test_strong_areas_require_at_least_two_attempts(rag_with_10_topics) -> None:
    """A single correct answer should NOT make a topic 'strong'."""
    session = _make_session()
    session.record_mcq_result("Tensors", correct=True)  # only 1 attempt

    report = build_report(session)
    assert "Tensors" not in report.strong_areas


def test_strong_areas_with_high_score_appear(rag_with_10_topics) -> None:
    """Two correct answers (100%) qualifies as strong."""
    session = _make_session()
    session.record_mcq_result("Tensors", correct=True)
    session.record_mcq_result("Tensors", correct=True)

    report = build_report(session)
    assert "Tensors" in report.strong_areas


def test_weak_areas_appear_in_report(rag_with_10_topics) -> None:
    """Two wrong answers means weak; report should surface it."""
    session = _make_session()
    session.record_mcq_result("Autograd", correct=False)
    session.record_mcq_result("Autograd", correct=False)

    report = build_report(session)
    assert "Autograd" in report.weak_areas


# ── streak ───────────────────────────────────────────────────────────────────


def test_streak_zero_when_no_activity() -> None:
    assert _compute_streak([], today=date(2026, 6, 1)) == 0


def test_streak_counts_consecutive_days_ending_today() -> None:
    today = date(2026, 6, 5)
    activity = [date(2026, 6, 3), date(2026, 6, 4), date(2026, 6, 5)]
    assert _compute_streak(activity, today) == 3


def test_streak_uses_yesterday_grace_when_today_missing() -> None:
    """User who studied yesterday but not yet today keeps the streak."""
    today = date(2026, 6, 5)
    activity = [date(2026, 6, 3), date(2026, 6, 4)]  # no today
    assert _compute_streak(activity, today) == 2


def test_streak_broken_after_two_silent_days() -> None:
    """Two consecutive silent days breaks the streak (returns 0)."""
    today = date(2026, 6, 5)
    activity = [date(2026, 6, 1), date(2026, 6, 2)]  # last activity 3+ days ago
    assert _compute_streak(activity, today) == 0


def test_streak_ignores_isolated_old_activity() -> None:
    """Old isolated activity not adjacent to today shouldn't count."""
    today = date(2026, 6, 5)
    activity = [date(2026, 5, 1), date(2026, 6, 4)]
    assert _compute_streak(activity, today) == 1


# ── recommendation branches ──────────────────────────────────────────────────


def test_recommendation_prioritises_imminent_exam(rag_with_10_topics) -> None:
    """An exam within 7 days should dominate the recommendation."""
    session = _make_session()
    session.add_exam(
        ExamEntry(
            subject="Deep Learning",
            exam_date=date.today() + timedelta(days=3),
            topics=["CNN"],
        )
    )
    # Add a weak area; exam should still take priority.
    session.record_mcq_result("Tensors", correct=False)
    session.record_mcq_result("Tensors", correct=False)

    report = build_report(session)
    assert "Deep Learning" in report.recommendation


def test_recommendation_focuses_on_weakest_area_otherwise(rag_with_10_topics) -> None:
    """With no imminent exam, the weakest topic is highlighted."""
    session = _make_session()
    session.record_mcq_result("Autograd", correct=False)
    session.record_mcq_result("Autograd", correct=False)

    report = build_report(session)
    assert "Autograd" in report.recommendation


def test_recommendation_welcomes_new_users(rag_with_10_topics) -> None:
    """A user who hasn't covered anything should be welcomed."""
    session = _make_session()
    report = build_report(session)
    assert "Welcome" in report.recommendation or "overview" in report.recommendation.lower()


def test_recommendation_blocks_uninitialised_session(rag_with_10_topics) -> None:
    """No framework/deadline means we tell the user to onboard."""
    session = SessionState()
    report = build_report(session)
    assert "onboarding" in report.recommendation.lower()


def test_fresh_onboarded_session_is_ready_for_check_progress() -> None:
    """A user who just onboarded (no topics yet) should be allowed to check
    progress — they should see an empty report, not a misleading error."""
    from studymind.core.schemas import UserIntent

    session = SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date.today() + timedelta(days=14),
    )
    assert session.is_ready_for_intent(UserIntent.CHECK_PROGRESS) is True


# ── markdown rendering ───────────────────────────────────────────────────────


def test_format_report_renders_progress_bar_and_streak(rag_with_10_topics) -> None:
    session = _make_session()
    session.update_topics_covered("Topic00")
    report = build_report(session)

    rendered = format_report_as_markdown(report, session)
    assert "📊" in rendered
    assert "Completion:" in rendered
    assert "Streak:" in rendered
    assert "🔥" in rendered


def test_format_report_handles_empty_state(rag_with_10_topics) -> None:
    """A brand-new session should render without errors."""
    session = _make_session()
    report = build_report(session)
    rendered = format_report_as_markdown(report, session)
    assert "Completion:" in rendered


# ── progress bar primitive ───────────────────────────────────────────────────


def test_progress_bar_clamps_negative_to_zero() -> None:
    bar = _progress_bar(-50.0)
    assert "█" not in bar
    assert len(bar) == 20  # _BAR_WIDTH


def test_progress_bar_clamps_above_100() -> None:
    bar = _progress_bar(250.0)
    assert "░" not in bar
    assert len(bar) == 20
