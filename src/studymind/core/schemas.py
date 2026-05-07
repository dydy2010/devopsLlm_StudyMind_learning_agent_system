"""
Shared Pydantic schemas — SM-003
Owner: Robin Girardin

These models are the contracts between agents. All agents consume or produce
instances of these types. Changes require team sign-off.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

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
    UNKNOWN = "unknown"


# ── Analyzer ───────────────────────────────────────────────────────────────────


class AnalyzerOutput(BaseModel):
    topic: str
    summary: str
    source_chunks: list[str] = Field(default_factory=list)


# ── Generator ──────────────────────────────────────────────────────────────────


class ConceptCard(BaseModel):
    concept: str
    description: str  # 2-3 sentences
    code_example: str  # minimal Python snippet
    related_concepts: list[str] = Field(default_factory=list)


class MindMapOutput(BaseModel):
    mermaid_source: str  # valid Mermaid diagram string
    topic: str


class MCQ(BaseModel):
    question: str
    choices: dict[Literal["A", "B", "C", "D"], str]
    correct_answer: Literal["A", "B", "C", "D"]
    explanation: str


# ── Scheduler ─────────────────────────────────────────────────────────────────


class ScheduledSession(BaseModel):
    session_date: date
    topic: str
    activity_type: ActivityType
    estimated_duration_min: int


class LearningPlan(BaseModel):
    sessions: list[ScheduledSession]
    weak_areas_prioritised: list[str] = Field(default_factory=list)


# ── Orchestrator ──────────────────────────────────────────────────────────────


class OrchestratorResponse(BaseModel):
    intent: UserIntent
    message: str  # natural-language reply shown to the user
    mindmap: MindMapOutput | None = None
    mcqs: list[MCQ] | None = None
    concept_card: ConceptCard | None = None
    learning_plan: LearningPlan | None = None
