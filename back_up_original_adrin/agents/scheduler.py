"""Scheduler agent — creates a study plan grounded in the indexed documentation.

Always runs AFTER the Analyzer so ChromaDB already contains the topic's content.
Queries ChromaDB for high-level overview chunks, passes them to the LLM as context,
and produces a week-by-week plan that reflects what the docs actually cover —
not just what the LLM generally knows about the topic.

Writes the structured plan into state["plan"] and returns a human-readable string.
state["progress"] is included so returning users get an updated plan that skips
completed weeks.
"""

import json
import logging

from back_up_original_adrin.config import LLM_MODEL, llm
from back_up_original_adrin.state import State
from back_up_original_adrin.utils.chroma import get_or_create_collection
from back_up_original_adrin.utils.embeddings import embed_batch

logger = logging.getLogger(__name__)


SCHEDULER_SYSTEM_PROMPT = """You are an expert study planner. Given a topic, a target proficiency
deadline, the learner's existing progress, and excerpts from the official documentation,
produce a JSON study plan that breaks the work into weekly milestones.

The plan must be grounded in the documentation excerpts provided — do not invent
topics that are not covered in the docs.

Return JSON exactly in this shape (no prose, no markdown fences):

{
  "week_1": {"focus": "<short title>", "tasks": ["task 1", "task 2", ...]},
  "week_2": {"focus": "...", "tasks": [...]}
}

Rules:
- Number of weeks must fit between today and the deadline.
- Each week must have a clear focus and 3-6 concrete tasks.
- Tasks must correspond to topics actually present in the documentation excerpts.
- If the learner already has progress on certain topics, skip or condense those weeks.
"""
# TODO: replace free-form JSON with a Pydantic schema + structured outputs once
# the model and provider both support it reliably (Ollama JSON mode is best-effort).


def _get_doc_context(topic: str) -> str:
    """Query ChromaDB for high-level overview chunks to ground the study plan."""
    try:
        collection = get_or_create_collection(topic)
        # Query for introductory and overview content — these chunks give the
        # Scheduler the best picture of what the docs actually cover.
        overview_embedding = embed_batch(
            ["introduction overview getting started table of contents index"]
        )[0]
        results = collection.query(
            query_embeddings=[overview_embedding],
            n_results=10,
            # TODO: tune n_results — more chunks gives broader coverage but
            # increases the LLM prompt size. 10 is a reasonable starting point.
        )
        chunks = (results.get("documents") or [[]])[0]
        return "\n\n".join(chunks) if chunks else ""
    except Exception:
        logger.warning("Could not query ChromaDB for doc context — scheduling without it")
        return ""


def _format_plan(plan: dict) -> str:
    if not plan:
        return "(empty plan)"
    if "raw" in plan:
        return plan["raw"]

    lines: list[str] = []
    for week_key in sorted(plan.keys()):
        week = plan[week_key] or {}
        focus = week.get("focus", "")
        tasks = week.get("tasks", [])
        lines.append(f"**{week_key.replace('_', ' ').title()} — {focus}**")
        for task in tasks:
            lines.append(f"  - {task}")
    return "\n".join(lines)


def schedule(topic: str, deadline: str, state: State) -> str:
    doc_context = _get_doc_context(topic)

    context_block = (
        f"Relevant documentation excerpts:\n{doc_context}\n\n"
        if doc_context
        else "No documentation excerpts available — use general knowledge.\n\n"
    )

    user_msg = (
        f"Topic: {topic}\n"
        f"Deadline: {deadline}\n"
        f"Current progress: {json.dumps(state.get('progress', {}))}\n\n"
        f"{context_block}"
        "Build the JSON study plan now."
    )

    completion = llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SCHEDULER_SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        response_format={"type": "json_object"},
    )
    raw = completion.choices[0].message.content or ""

    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Scheduler returned non-JSON, storing raw: %r", raw[:200])
        plan = {"raw": raw}

    state["plan"] = plan
    return (
        f"Here is a draft study plan for **{topic}** by {deadline}, "
        f"based on the official documentation:\n\n"
        f"{_format_plan(plan)}\n\n"
        "Does this plan work for you?"
    )