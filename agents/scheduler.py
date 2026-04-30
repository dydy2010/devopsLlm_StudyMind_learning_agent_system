"""Scheduler agent — turns (topic, deadline) into a week-by-week study plan.

Returns a human-readable summary string for the chat UI and writes the
structured plan into state["plan"] so the Generator and future turns can
reference it. state["progress"] is included in the prompt so a returning
user gets an updated plan that respects what they've already completed.
"""

import json
import logging

from config import LLM_MODEL, llm
from state import State

logger = logging.getLogger(__name__)


SCHEDULER_SYSTEM_PROMPT = """You are an expert study planner. Given a topic, a target proficiency
deadline, and the learner's existing progress, produce a JSON study plan that
breaks the work into weekly milestones.

Return JSON exactly in this shape (no prose, no markdown fences):

{
  "week_1": {"focus": "<short title>", "tasks": ["task 1", "task 2", ...]},
  "week_2": {"focus": "...", "tasks": [...]}
}

Rules:
- Number of weeks must fit between today and the deadline.
- Each week must have a clear focus and 3-6 concrete tasks.
- If the learner already has progress on certain topics, skip or condense
  those weeks instead of repeating the material.
"""
# TODO: replace free-form JSON with a Pydantic schema + structured outputs once
# the model and provider both support it reliably (Ollama JSON mode is best-effort).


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
    user_msg = (
        f"Topic: {topic}\n"
        f"Deadline: {deadline}\n"
        f"Current progress: {json.dumps(state.get('progress', {}))}\n"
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
        f"Here is a draft study plan for {topic} by {deadline}:\n\n"
        f"{_format_plan(plan)}\n\n"
        "Does this plan work for you?"
    )
