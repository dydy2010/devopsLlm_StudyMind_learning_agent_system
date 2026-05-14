"""Intent → renderer dispatch."""

from __future__ import annotations

from studymind.core.schemas import OrchestratorResponse, UserIntent
from studymind.frontend.renderers import (
    render_concept_card,
    render_learning_plan,
    render_mcq,
    render_mindmap,
    render_overview,
    render_progress,
    render_unknown,
)

RENDERERS: dict[UserIntent, callable] = {
    UserIntent.GET_OVERVIEW: render_overview,
    UserIntent.GENERATE_MINDMAP: render_mindmap,
    UserIntent.EXPLAIN_CONCEPT: render_concept_card,
    UserIntent.SCHEDULE_SESSION: render_learning_plan,
    UserIntent.CHECK_PROGRESS: render_progress,
    UserIntent.PRACTICE_MCQ: render_mcq,
    UserIntent.UNKNOWN: render_unknown,
}


async def dispatch(response: OrchestratorResponse) -> None:
    renderer = RENDERERS.get(response.intent, render_unknown)
    await renderer(response)
