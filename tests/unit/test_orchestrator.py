"""Unit tests for OrchestratorAgent core routing (BDL-20).

These tests verify the MVP orchestrator contract:
- classify a message into a stable intent
- route to the expected downstream dependency
- update session state where needed
- fail safely when setup is incomplete or the request is unknown
- exam-registry intents (register / list / remove)
- SCHEDULE_SESSION and CHECK_PROGRESS render markdown in response.message
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.schemas import (
    ActivityType,
    AnalyzerOutput,
    ConceptCard,
    ExamEntry,
    LearningPlan,
    MindMapOutput,
    ProficiencyLevel,
    ScheduledSession,
    UserIntent,
)
from studymind.core.session_state import SessionState


@pytest.fixture
def empty_rag(monkeypatch) -> None:
    """Inject an empty fake RAG so scheduler/progress paths can run."""
    fake_store = MagicMock()
    fake_store.get_all_documents.return_value = []
    fake_module = ModuleType("studymind.rag.vector_store")
    fake_module.VectorStore = MagicMock(return_value=fake_store)
    monkeypatch.setitem(sys.modules, "studymind.rag.vector_store", fake_module)


class _FakeAnalyzer:
    """Minimal analyzer stub returning deterministic topic/summary data."""

    def run(self, query: str, session: SessionState | None = None, intent: UserIntent | None = None) -> AnalyzerOutput:
        return AnalyzerOutput(topic="Autograd", summary=f"Summary for: {query}")


class _FakeGenerator:
    """Minimal generator stub for mindmap and concept-card branches."""

    def generate_mindmap(self, analyzer_output: AnalyzerOutput) -> MindMapOutput:
        return MindMapOutput(topic=analyzer_output.topic, mermaid_source="graph TD;A-->B")

    def generate_concept_card(self, concept: str, analyzer_output: AnalyzerOutput) -> ConceptCard:
        return ConceptCard(
            concept=concept,
            description="Autograd computes gradients.",
            code_example="import torch",
            related_concepts=["Tensor"],
        )


class _FakeScheduler:
    """Minimal scheduler stub returning one predictable learning session."""

    def run(self, session: SessionState) -> LearningPlan:
        return LearningPlan(
            sessions=[
                ScheduledSession(
                    session_date=date(2026, 6, 2),
                    topic="Autograd",
                    activity_type=ActivityType.STUDY,
                    estimated_duration_min=45,
                )
            ],
            weak_areas_prioritised=["Autograd"],
        )


def _make_ready_session() -> SessionState:
    """Create a session that already passed onboarding checks."""
    return SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.BEGINNER,
        deadline=date(2026, 6, 30),
    )


def test_classify_intent_mindmap_keyword() -> None:
    """Keyword classification should map mindmap-like input to the right intent."""
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())
    assert agent.classify_intent("please generate a mindmap") == UserIntent.GENERATE_MINDMAP


def test_run_generates_overview_and_updates_topics() -> None:
    """Overview requests should call analyzer, return summary text, and track topic use."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("give me an overview", session)

    assert response.intent == UserIntent.GET_OVERVIEW
    assert "Summary for" in response.message
    assert "Autograd" in session.topics_covered
    assert len(session.conversation_history) == 2


def test_run_schedule_session_returns_learning_plan() -> None:
    """Schedule requests should route to scheduler and attach a learning plan."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("create a study schedule", session)

    assert response.intent == UserIntent.SCHEDULE_SESSION
    assert response.learning_plan is not None
    assert response.learning_plan.sessions[0].topic == "Autograd"


def test_run_unknown_intent_fallback() -> None:
    """Unclassified input should return a safe fallback response."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("blabla ???", session)

    assert response.intent == UserIntent.UNKNOWN
    assert "could not classify" in response.message.lower()


def test_run_requires_initialisation_for_schedule() -> None:
    """Scheduling should be blocked when onboarding data is still missing."""
    session = SessionState()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("schedule for me", session)

    assert response.intent == UserIntent.UNKNOWN
    assert "onboarding" in response.message.lower()


# ── exam-registry intents ────────────────────────────────────────────────────


def test_classify_register_exam_intent() -> None:
    """Messages starting with 'register exam' must classify as REGISTER_EXAM."""
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())
    assert (
        agent.classify_intent("register exam: DL, date: 2026-06-15, topics: CNN")
        == UserIntent.REGISTER_EXAM
    )


def test_classify_list_exams_intent() -> None:
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())
    assert agent.classify_intent("show my exams") == UserIntent.LIST_EXAMS


def test_register_exam_adds_entry_to_session() -> None:
    """A valid register-exam command persists the entry in session.exam_registry."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    target_date = (date.today() + timedelta(days=20)).isoformat()
    response = agent.run(
        f"register exam: Deep Learning, date: {target_date}, topics: CNN, RNN",
        session,
    )

    assert response.intent == UserIntent.REGISTER_EXAM
    assert len(session.exam_registry) == 1
    assert session.exam_registry[0].subject == "Deep Learning"
    assert "Deep Learning" in response.message


def test_register_exam_with_bad_format_returns_hint() -> None:
    """Bad format returns the format hint without modifying state."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("register exam please", session)

    assert response.intent == UserIntent.REGISTER_EXAM
    assert session.exam_registry == []
    assert "register exam" in response.message.lower()


def test_register_exam_rejects_past_date() -> None:
    """An exam date in the past must be rejected with a clear message."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    past_date = (date.today() - timedelta(days=5)).isoformat()
    response = agent.run(
        f"register exam: Past Exam, date: {past_date}, topics: t1", session
    )

    assert session.exam_registry == []
    assert "past" in response.message.lower()


def test_list_exams_when_empty_returns_helpful_message() -> None:
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("list exams", session)

    assert response.intent == UserIntent.LIST_EXAMS
    assert "no exams" in response.message.lower()


def test_list_exams_renders_table() -> None:
    session = _make_ready_session()
    session.add_exam(
        ExamEntry(
            subject="Finals",
            exam_date=date.today() + timedelta(days=5),
            topics=["CNN", "RNN"],
        )
    )
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("show my exams", session)

    assert "Finals" in response.message
    assert "| Subject" in response.message


def test_remove_exam_removes_when_present() -> None:
    session = _make_ready_session()
    session.add_exam(
        ExamEntry(subject="MLOps", exam_date=date.today() + timedelta(days=10))
    )
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("remove exam: MLOps", session)

    assert response.intent == UserIntent.REMOVE_EXAM
    assert session.exam_registry == []
    assert "Removed" in response.message


def test_remove_exam_with_unknown_subject_returns_not_found() -> None:
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("remove exam: Nonexistent", session)

    assert "No exam found" in response.message


# ── markdown response payloads ───────────────────────────────────────────────


def test_schedule_session_response_message_is_markdown_table(empty_rag) -> None:
    """The scheduler response should now contain a self-contained markdown table."""
    session = _make_ready_session()
    # Use the real SchedulerAgent (not the fake) so we exercise the formatter.
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator())

    response = agent.run("schedule my learning", session)

    assert response.intent == UserIntent.SCHEDULE_SESSION
    assert "| Date | Topic | Activity | Duration |" in response.message
    assert response.learning_plan is not None


def test_check_progress_response_attaches_structured_report(empty_rag) -> None:
    """CHECK_PROGRESS should populate both the markdown message and the structured report."""
    session = _make_ready_session()
    session.update_topics_covered("Autograd")  # gives an active day
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator())

    response = agent.run("how am i doing", session)

    assert response.intent == UserIntent.CHECK_PROGRESS
    assert response.progress_report is not None
    assert "Completion:" in response.message
    assert "📊" in response.message


# ── compact conversation-history storage for artefact intents ────────────────


def test_schedule_session_stores_compact_summary_in_history(empty_rag) -> None:
    """The full markdown plan must NOT bloat conversation_history."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator())

    response = agent.run("schedule my learning", session)

    # User-facing message stays full.
    assert len(response.message) > 200
    # Stored history is a short one-liner, not the full table.
    last_assistant_msg = session.conversation_history[-1]
    assert last_assistant_msg["role"] == "assistant"
    assert len(last_assistant_msg["content"]) < 200
    assert "Generated a learning plan" in last_assistant_msg["content"]


def test_check_progress_stores_compact_summary_in_history(empty_rag) -> None:
    """Progress reports go in compact form to history."""
    session = _make_ready_session()
    session.update_topics_covered("Autograd")
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator())

    response = agent.run("how am i doing", session)

    last_assistant_msg = session.conversation_history[-1]
    assert "Progress" in last_assistant_msg["content"]
    assert "streak" in last_assistant_msg["content"]
    # Compact form must not contain the markdown table characters.
    assert "Completion:" not in last_assistant_msg["content"]
    assert len(last_assistant_msg["content"]) < 200


def test_list_exams_stores_only_headline_in_history() -> None:
    """LIST_EXAMS table can be huge — history keeps only the heading line."""
    session = _make_ready_session()
    for i in range(5):
        session.add_exam(
            ExamEntry(
                subject=f"Exam{i}",
                exam_date=date.today() + timedelta(days=i + 1),
                topics=[f"t{j}" for j in range(5)],
            )
        )
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("list exams", session)

    last_assistant_msg = session.conversation_history[-1]
    assert "📆" in last_assistant_msg["content"]
    assert "| Exam0" not in last_assistant_msg["content"]  # table rows excluded


def test_non_artefact_intent_stores_full_message_in_history() -> None:
    """Analyzer / mindmap / concept-card responses are short — keep them verbatim."""
    session = _make_ready_session()
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())

    response = agent.run("give me an overview of autograd", session)

    last_assistant_msg = session.conversation_history[-1]
    assert last_assistant_msg["content"] == response.message


# ── hybrid LLM classification ────────────────────────────────────────────────


def test_keyword_fast_path_no_llm_call() -> None:
    """Clear keywords route instantly; LLM client is never touched."""
    mock_llm = MagicMock()
    agent = OrchestratorAgent(llm_client=mock_llm)
    intent = agent.classify_intent("show my schedule")
    assert intent == UserIntent.SCHEDULE_SESSION
    mock_llm.chat.assert_not_called()


def test_ambiguous_message_triggers_llm_fallback() -> None:
    """When keywords return UNKNOWN, the LLM fallback resolves the intent."""
    mock_llm = MagicMock()
    mock_llm.chat.return_value = iter(["schedule_session"])
    agent = OrchestratorAgent(llm_client=mock_llm)
    intent = agent.classify_intent("I feel lost, what should I study today?")
    assert intent == UserIntent.SCHEDULE_SESSION
    mock_llm.chat.assert_called_once()


def test_llm_error_gracefully_falls_back() -> None:
    """If the LLM call raises an exception, return UNKNOWN safely."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = Exception("API error")
    agent = OrchestratorAgent(llm_client=mock_llm)
    intent = agent.classify_intent("something weird and ambiguous")
    assert intent == UserIntent.UNKNOWN


def test_cache_avoids_double_llm_call() -> None:
    """Calling classify_intent twice with the same message only hits the LLM once."""
    mock_llm = MagicMock()
    mock_llm.chat.return_value = iter(["schedule_session"])
    agent = OrchestratorAgent(llm_client=mock_llm)
    msg = "I feel lost, what should I study today?"
    agent.classify_intent(msg)
    agent.classify_intent(msg)
    assert mock_llm.chat.call_count == 1


def test_run_reuses_cached_intent() -> None:
    """orchestrator.run() should not re-pay the LLM when the cache already has the intent."""
    mock_llm = MagicMock()
    mock_llm.chat.return_value = iter(["schedule_session"])
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = SessionState(framework="PyTorch", deadline=date(2026, 6, 1))
    msg = "I feel lost, what should I study today?"
    agent.classify_intent(msg)   # first call — LLM hit
    response = agent.run(msg, session)  # internal classify — cache hit
    assert mock_llm.chat.call_count == 1
    assert response.intent == UserIntent.SCHEDULE_SESSION  # proves scheduler branch was reached


# ── conversational fallback for UNKNOWN intents ────────────────────────────


def test_unknown_intent_uses_conversational_fallback() -> None:
    """When intent is UNKNOWN and LLM client is available, use conversational fallback."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = [
        iter(["unknown"]),                        # classify_intent _llm_classify
        iter(["Hey! I'm StudyMind AI. Try: overview, mindmap, schedule."]),  # fallback
    ]
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = _make_ready_session()
    response = agent.run("who are you", session)
    assert response.intent == UserIntent.UNKNOWN
    assert "Hey! I'm StudyMind" in response.message
    assert mock_llm.chat.call_count == 2


def test_conversational_fallback_gracefully_degrades_on_llm_error() -> None:
    """If the conversational LLM call raises, return the static fallback message."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = [
        iter(["unknown"]),           # classify_intent _llm_classify
        Exception("API down"),       # _conversational_fallback crashes
    ]
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = _make_ready_session()
    response = agent.run("who are you", session)
    assert response.intent == UserIntent.UNKNOWN
    assert "could not classify" in response.message.lower()


def test_conversational_fallback_not_called_without_llm_client() -> None:
    """Without an LLM client the static fallback message is shown."""
    agent = OrchestratorAgent(_FakeAnalyzer(), _FakeGenerator(), _FakeScheduler())
    session = _make_ready_session()
    response = agent.run("who are you", session)
    assert response.intent == UserIntent.UNKNOWN
    assert "could not classify" in response.message.lower()


def test_conversational_fallback_works_before_onboarding() -> None:
    """Conversational fallback must not crash when session.framework is empty."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = [
        iter(["unknown"]),
        iter(["Hello! I'm here to help you learn. Try: overview, mindmap."]),
    ]
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = SessionState(framework="", deadline=date(2026, 6, 1))
    response = agent.run("hello", session)
    assert response.intent == UserIntent.UNKNOWN
    assert "Hello! I'm here" in response.message


def test_conversational_fallback_avoids_double_llm_call() -> None:
    """Calling run() twice with the same unknown message only pays the LLM once."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = [
        iter(["unknown"]),
        iter(["Hey there! StudyMind here. Try: overview."]),
    ]
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = _make_ready_session()
    msg = "who are you"
    agent.run(msg, session)   # first run: classify + fallback (2 calls)
    agent.run(msg, session)   # second run: both caches hit (0 calls)
    assert mock_llm.chat.call_count == 2


def test_conversational_fallback_respects_500_char_cap() -> None:
    """Very long LLM responses are truncated to 500 chars."""
    mock_llm = MagicMock()
    mock_llm.chat.side_effect = [
        iter(["unknown"]),
        iter(["x" * 2000]),        # ridiculously long response
    ]
    agent = OrchestratorAgent(
        _FakeAnalyzer(), _FakeGenerator(), _FakeScheduler(), llm_client=mock_llm
    )
    session = _make_ready_session()
    response = agent.run("rambling unclassifiable thing", session)
    assert response.intent == UserIntent.UNKNOWN
    assert len(response.message) <= 500
