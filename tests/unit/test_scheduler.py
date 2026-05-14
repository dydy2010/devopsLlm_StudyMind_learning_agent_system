"""Unit tests for agents.scheduler — SM-041.

Cover the deterministic core:
- short and long horizons
- new topics generate Ebbinghaus reviews
- weak topics get accelerated reviews
- exam_registry triggers exam-eve recap
- horizon = min(deadline, next exam)
- past horizon -> empty plan
- duplicates are collapsed
- markdown rendering works on populated and empty plans
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from studymind.agents.scheduler import (
    SchedulerAgent,
    SchedulerConfig,
    format_plan_as_markdown,
)
from studymind.core.schemas import ActivityType, ExamEntry, ProficiencyLevel
from studymind.core.session_state import SessionState


# ── helpers ──────────────────────────────────────────────────────────────────


def _inject_fake_rag(monkeypatch, topics: list[str]) -> None:
    """Replace studymind.rag.vector_store with a fake exposing the given topics.

    Avoids depending on a real RAG installation for unit tests.
    """
    fake_store = MagicMock()
    fake_store.get_all_documents.return_value = [
        SimpleNamespace(metadata={"section": t}) for t in topics
    ]
    fake_module = ModuleType("studymind.rag.vector_store")
    fake_module.VectorStore = MagicMock(return_value=fake_store)
    monkeypatch.setitem(sys.modules, "studymind.rag.vector_store", fake_module)


@pytest.fixture
def empty_rag(monkeypatch) -> None:
    """Default fixture: RAG store empty -> scheduler uses DEFAULT_PYTORCH_TOPICS."""
    _inject_fake_rag(monkeypatch, [])


def _make_session(
    *,
    deadline_in_days: int = 14,
    framework: str = "PyTorch",
) -> SessionState:
    return SessionState(
        framework=framework,
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date.today() + timedelta(days=deadline_in_days),
    )


# ── deterministic plan: structure ────────────────────────────────────────────


def test_returns_learning_plan_with_sessions(empty_rag) -> None:
    """A fresh learner with a 14-day window should get a non-empty plan."""
    session = _make_session(deadline_in_days=14)
    agent = SchedulerAgent()

    plan = agent.run(session)

    assert plan.sessions, "scheduler should produce at least one session"
    assert all(s.estimated_duration_min > 0 for s in plan.sessions)


def test_first_session_is_today_and_a_study_activity(empty_rag) -> None:
    """Day 0 should be a new-topic study session."""
    session = _make_session(deadline_in_days=14)
    plan = SchedulerAgent().run(session)

    first = plan.sessions[0]
    assert first.session_date == date.today()
    assert first.activity_type == ActivityType.STUDY


def test_each_new_topic_gets_at_least_one_review(empty_rag) -> None:
    """For a 14-day window, every new topic studied should also have a review."""
    session = _make_session(deadline_in_days=14)
    plan = SchedulerAgent().run(session)

    studied_topics = {s.topic for s in plan.sessions if s.activity_type == ActivityType.STUDY}
    reviewed_topics = {s.topic for s in plan.sessions if s.activity_type == ActivityType.REVIEW}

    # Every studied topic should have at least one Ebbinghaus review within horizon.
    assert studied_topics.issubset(reviewed_topics)


def test_sessions_are_sorted_by_date(empty_rag) -> None:
    """The output sessions must be chronologically ordered."""
    plan = SchedulerAgent().run(_make_session(deadline_in_days=14))
    dates = [s.session_date for s in plan.sessions]
    assert dates == sorted(dates)


# ── deterministic plan: weak areas ───────────────────────────────────────────


def test_weak_areas_are_prioritised_with_accelerated_reviews(empty_rag) -> None:
    """Topics with score < 60% should appear as REVIEW sessions on today, +2, +5."""
    session = _make_session(deadline_in_days=14)
    # Simulate two MCQs both wrong -> weak area.
    session.record_mcq_result("Autograd", correct=False)
    session.record_mcq_result("Autograd", correct=False)

    plan = SchedulerAgent().run(session)
    autograd_reviews = [
        s for s in plan.sessions
        if s.topic == "Autograd" and s.activity_type == ActivityType.REVIEW
    ]
    assert "Autograd" in plan.weak_areas_prioritised
    assert len(autograd_reviews) >= 2  # at least today + one more in [+2, +5]


# ── deterministic plan: exam awareness ───────────────────────────────────────


def test_exam_registry_inserts_recap_one_day_before(empty_rag) -> None:
    """Every registered exam should produce a RECAP session the day before."""
    session = _make_session(deadline_in_days=21)
    exam_date = date.today() + timedelta(days=10)
    session.add_exam(
        ExamEntry(subject="Deep Learning", exam_date=exam_date, topics=["CNN", "RNN"])
    )

    plan = SchedulerAgent().run(session)
    recaps = [
        s for s in plan.sessions
        if s.session_date == exam_date - timedelta(days=1)
        and s.activity_type == ActivityType.RECAP
    ]
    recap_topics = {s.topic for s in recaps}
    assert {"CNN", "RNN"}.issubset(recap_topics)


def test_horizon_is_min_of_deadline_and_next_exam(empty_rag) -> None:
    """A nearer exam should pull the horizon in, shortening the plan."""
    session = _make_session(deadline_in_days=30)
    near_exam = date.today() + timedelta(days=5)
    session.add_exam(ExamEntry(subject="Quiz", exam_date=near_exam, topics=[]))

    plan = SchedulerAgent().run(session)
    last_date = max(s.session_date for s in plan.sessions)
    assert last_date <= near_exam


# ── deterministic plan: edge cases ───────────────────────────────────────────


def test_past_deadline_returns_empty_plan(empty_rag) -> None:
    """If the deadline is in the past, no sessions are returned."""
    session = _make_session(deadline_in_days=-5)
    plan = SchedulerAgent().run(session)
    assert plan.sessions == []


def test_no_new_study_sessions_when_horizon_is_one_day_away(empty_rag) -> None:
    """When only 1 day remains (e.g. exam tomorrow), no new STUDY sessions
    should be scheduled — a student shouldn't start a fresh topic the day
    before their exam. Only REVIEW / RECAP sessions are acceptable then."""
    session = _make_session(deadline_in_days=1)
    plan = SchedulerAgent().run(session)
    study_sessions = [s for s in plan.sessions if s.activity_type == ActivityType.STUDY]
    assert study_sessions == [], "no new STUDY sessions expected with 1 day left"


def test_no_duplicate_sessions(empty_rag) -> None:
    """No two sessions should share the same (date, topic, activity)."""
    session = _make_session(deadline_in_days=14)
    session.record_mcq_result("Autograd", correct=False)
    session.record_mcq_result("Autograd", correct=False)

    plan = SchedulerAgent().run(session)
    keys = {(s.session_date, s.topic.casefold(), s.activity_type.value) for s in plan.sessions}
    assert len(keys) == len(plan.sessions)


def test_config_overrides_durations(empty_rag) -> None:
    """SchedulerConfig should change the durations emitted by the scheduler."""
    config = SchedulerConfig(
        new_topic_duration_min=99,
        review_duration_min=11,
        recap_duration_min=77,
    )
    agent = SchedulerAgent(config=config)
    plan = agent.run(_make_session(deadline_in_days=14))

    by_activity = {s.activity_type: s.estimated_duration_min for s in plan.sessions}
    assert by_activity.get(ActivityType.STUDY) == 99
    assert by_activity.get(ActivityType.REVIEW) == 11


# ── LLM polish: optional path ────────────────────────────────────────────────


def test_llm_polish_is_skipped_when_no_client(empty_rag) -> None:
    """Without an injected client, run() returns the deterministic plan unchanged."""
    plan = SchedulerAgent(llm_client=None).run(_make_session(deadline_in_days=14))
    assert plan.sessions  # still works without LLM


def test_llm_polish_falls_back_silently_on_error(empty_rag) -> None:
    """If LLM polish raises, the deterministic plan is returned without crashing."""
    fake_client = MagicMock()
    fake_client.chat.side_effect = RuntimeError("provider down")

    config = SchedulerConfig(enable_llm_enhanced=True)
    agent = SchedulerAgent(llm_client=fake_client, config=config)
    plan = agent.run(_make_session(deadline_in_days=14))

    # Plan still produced even though LLM polish would fail if called.
    assert plan.sessions


# ── markdown formatter ───────────────────────────────────────────────────────


def test_format_plan_as_markdown_includes_table_header_and_rows(empty_rag) -> None:
    plan = SchedulerAgent().run(_make_session(deadline_in_days=14))
    rendered = format_plan_as_markdown(plan, session=_make_session(deadline_in_days=14))

    assert "| Date | Topic | Activity | Duration |" in rendered
    assert "📅" in rendered
    assert "min" in rendered


def test_format_plan_as_markdown_handles_empty_plan() -> None:
    from studymind.core.schemas import LearningPlan

    rendered = format_plan_as_markdown(LearningPlan(sessions=[]))
    assert "No sessions could be scheduled" in rendered
