"""Unit tests for OrchestratorAgent core routing (BDL-20).

These tests verify the MVP orchestrator contract:
- classify a message into a stable intent
- route to the expected downstream dependency
- update session state where needed
- fail safely when setup is incomplete or the request is unknown
"""

from datetime import date

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.schemas import (
    ActivityType,
    AnalyzerOutput,
    ConceptCard,
    LearningPlan,
    MindMapOutput,
    ProficiencyLevel,
    ScheduledSession,
    UserIntent,
)
from studymind.core.session_state import SessionState


class _FakeAnalyzer:
    """Minimal analyzer stub returning deterministic topic/summary data."""

    def run(self, query: str) -> AnalyzerOutput:
        return AnalyzerOutput(topic="Autograd", summary=f"Summary for: {query}", source_chunks=["c1"])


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
