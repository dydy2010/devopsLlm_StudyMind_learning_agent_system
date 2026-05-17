"""
Shared Pydantic schemas — SM-003
Owner: Robin Girardin

These models are the contracts between agents. All agents consume or produce
instances of these types. Changes require team sign-off.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal, TypeAlias

from pydantic import BaseModel, Field

# ── Enums ──────────────────────────────────────────────────────────────────────


class ProficiencyLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class ActivityType(StrEnum):
    STUDY = "study"
    PRACTICE_MCQ = "practice_mcq"
    REVIEW = "review"
    RECAP = "recap"


class UserIntent(StrEnum):
    GET_OVERVIEW = "get_overview"
    GENERATE_MINDMAP = "generate_mindmap"
    PRACTICE_MCQ = "practice_mcq"
    EXPLAIN_CONCEPT = "explain_concept"
    CHECK_PROGRESS = "check_progress"
    SCHEDULE_SESSION = "schedule_session"
    REGISTER_EXAM = "register_exam"
    LIST_EXAMS = "list_exams"
    REMOVE_EXAM = "remove_exam"
    UNKNOWN = "unknown"


class ExamPriority(StrEnum):
    HIGH = "high"  # < 7 days away
    MEDIUM = "medium"  # < 14 days away
    LOW = "low"  # >= 14 days away


# ── Analyzer ───────────────────────────────────────────────────────────────────


class SourceChunk(BaseModel):
    """One retrieved documentation chunk with provenance and relevance.

    Produced by `studymind.rag.retriever.retrieve()` and consumed by the
    AnalyzerAgent. The `score` field carries the cross-encoder reranker logit
    when the retriever was called with ``return_scores=True``; it is *None*
    otherwise (e.g. in unit-test fixtures or legacy callers).

    Treat ``score is None`` as "no relevance signal — assume in-scope". A
    real numeric score is required to trigger the out-of-scope short-circuit.
    """

    text: str
    source: str  # filename, e.g. "nn.md"
    url: str  # original docs URL
    section: str  # breadcrumb, e.g. "torch.nn > Linear"
    score: float | None = None  # cross-encoder reranker logit; None if not requested


# Narrow alias: the analyzer only ever produces / accepts these three intents.
# Constraining the type at the boundary prevents callers from passing nonsense
# values like UserIntent.REGISTER_EXAM and silently falling through to a default
# template. mypy and Pydantic both reject the other seven UserIntent values at
# call sites — illegal states are unrepresentable.
AnalyzerIntent: TypeAlias = Literal[
    UserIntent.GET_OVERVIEW,
    UserIntent.GENERATE_MINDMAP,
    UserIntent.EXPLAIN_CONCEPT,
]


class AnalyzerOutput(BaseModel):
    """Structured output of the AnalyzerAgent.

    Consumed directly by the Orchestrator (for the user-facing reply via
    ``summary``) and by the Generator (for mind maps and concept cards). The
    Orchestrator additionally uses ``topic`` to update ``SessionState.topics_covered``,
    so it MUST be a canonical name from the framework's topic catalog — not
    the raw user query.

    Fields:
        topic: Canonical topic name (e.g. ``"nn.Module"``, ``"Autograd"``).
            Resolved via ``_canonicalize_topic()``.
        summary: LLM-generated answer, calibrated to the learner's level
            (BEGINNER/INTERMEDIATE/ADVANCED) and shaped by the requested intent.
        source_chunks: Retrieved chunks with full provenance (citations) and
            optional reranker scores. Empty when ``is_in_scope=False``.
        is_in_scope: ``False`` when the max reranker score falls below
            ``settings.out_of_scope_score_threshold``. Callers (Orchestrator)
            short-circuit downstream agents in that case.
        intent: Echo of the intent the Orchestrator passed to ``run()``. Used
            by downstream components to know what shape ``summary`` has.
        is_weak_area: ``True`` when the canonical topic appears in
            ``session.get_weak_areas()``. Triggers extra reinforcement
            retrieval and a stronger pedagogical tone in the summary.
    """

    topic: str
    summary: str
    source_chunks: list[SourceChunk] = Field(default_factory=list)
    is_in_scope: bool = True
    intent: AnalyzerIntent = UserIntent.GET_OVERVIEW
    is_weak_area: bool = False


# ── Generator ──────────────────────────────────────────────────────────────────


class ConceptCard(BaseModel):
    concept: str
    definition: str  # 2-3 sentence definition
    when_to_use: str  # 1-2 sentences on practical application
    key_api: str  # most important classes/functions (prose or bullets)
    code_example: str  # minimal runnable Python snippet
    pitfall: str  # 1-2 sentences on the most common mistake


class MindMapOutput(BaseModel):
    mermaid_source: str  # valid Mermaid diagram string
    topic: str


class MCQ(BaseModel):
    question: str
    choices: dict[Literal["A", "B", "C", "D"], str]
    correct_answer: Literal["A", "B", "C", "D"]
    explanation: str


# ── Scheduler ─────────────────────────────────────────────────────────────────────


class ExamEntry(BaseModel):
    """A single exam the user wants to prepare for.

    Coexists with `SessionState.deadline` (overall framework mastery deadline).
    The scheduler treats exams as checkpoints within that deadline and weights
    nearby exams higher.
    """

    subject: str
    exam_date: date
    topics: list[str] = Field(default_factory=list)

    def days_until(self, today: date | None = None) -> int:
        """Days remaining until the exam. Negative if past."""
        reference = today or date.today()
        return (self.exam_date - reference).days

    def priority(self, today: date | None = None) -> ExamPriority:
        """Auto-computed urgency bucket based on days_until."""
        d = self.days_until(today)
        if d < 7:
            return ExamPriority.HIGH
        if d < 14:
            return ExamPriority.MEDIUM
        return ExamPriority.LOW


class ScheduledSession(BaseModel):
    session_date: date
    topic: str
    activity_type: ActivityType
    estimated_duration_min: int


class LearningPlan(BaseModel):
    sessions: list[ScheduledSession]
    weak_areas_prioritised: list[str] = Field(default_factory=list)


# ── Progress Tracker ─────────────────────────────────────────────────────────────


class ProgressReport(BaseModel):
    """Snapshot of the learner's progress, built from SessionState by core.progress.

    Pure data — no LLM call needed to construct it. The `recommendation` field
    is template-generated by default; an optional LLM polish step can replace
    it with a more nuanced message.
    """

    total_topics: int
    topics_covered: int
    completion_percentage: float
    weak_areas: list[str] = Field(default_factory=list)
    strong_areas: list[str] = Field(default_factory=list)
    study_streak: int = 0
    days_until_deadline: int | None = None
    next_exam: ExamEntry | None = None
    recommendation: str = ""


# ── Orchestrator ──────────────────────────────────────────────────────────────


class OrchestratorResponse(BaseModel):
    intent: UserIntent
    message: str  # natural-language reply shown to the user
    mindmap: MindMapOutput | None = None
    mcqs: list[MCQ] | None = None
    concept_card: ConceptCard | None = None
    learning_plan: LearningPlan | None = None
    progress_report: ProgressReport | None = None
