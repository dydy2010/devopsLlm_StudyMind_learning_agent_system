"""Artefact → Chainlit UI renderers."""

from __future__ import annotations

import chainlit as cl

from studymind.core.schemas import (
    MCQ,
    ConceptCard,
    LearningPlan,
    MindMapOutput,
    OrchestratorResponse,
)


async def render_overview(response: OrchestratorResponse) -> None:
    await cl.Message(content=response.message).send()


async def render_mindmap(response: OrchestratorResponse) -> None:
    if response.mindmap is None:
        await cl.Message(content=response.message).send()
        return
    mm: MindMapOutput = response.mindmap
    content = f"{response.message}\n\n```mermaid\n{mm.mermaid_source}\n```"
    await cl.Message(content=content).send()


async def render_concept_card(response: OrchestratorResponse) -> None:
    if response.concept_card is None:
        await cl.Message(content=response.message).send()
        return
    cc: ConceptCard = response.concept_card
    content = (
        f"{response.message}\n\n"
        f"### 📇 {cc.concept}\n\n"
        f"{cc.description}\n\n"
        f"**Code example:**\n```python\n{cc.code_example}\n```\n\n"
        f"**Related:** {', '.join(cc.related_concepts)}"
    )
    await cl.Message(content=content).send()


async def render_learning_plan(response: OrchestratorResponse) -> None:
    if response.learning_plan is None:
        await cl.Message(content=response.message).send()
        return
    plan: LearningPlan = response.learning_plan
    lines = [
        response.message,
        "",
        "| Date | Topic | Activity | Duration |",
        "|------|-------|----------|----------|",
    ]
    for sess in plan.sessions:
        lines.append(
            f"| {sess.session_date} | {sess.topic} | {sess.activity_type.value} | "
            f"{sess.estimated_duration_min} min |"
        )
    if plan.weak_areas_prioritised:
        lines.append("")
        lines.append(f"**Prioritised weak areas:** {', '.join(plan.weak_areas_prioritised)}")
    await cl.Message(content="\n".join(lines)).send()


async def render_progress(response: OrchestratorResponse) -> None:
    await cl.Message(content=response.message).send()


async def render_mcq(response: OrchestratorResponse) -> None:
    if not response.mcqs:
        await cl.Message(content=response.message).send()
        return
    await cl.Message(content=response.message).send()
    for mcq in response.mcqs:
        await _ask_single_mcq(mcq)


async def _ask_single_mcq(mcq: MCQ) -> None:
    choices_text = "\n".join(f"{k}) {v}" for k, v in mcq.choices.items())
    question_msg = f"**{mcq.question}**\n\n{choices_text}\n\nReply with the letter (A, B, C, D)."
    answer_res = await cl.AskUserMessage(content=question_msg, timeout=120).send()
    user_answer = (answer_res or {}).get("output", "").strip().upper()
    is_correct = user_answer == mcq.correct_answer.upper()
    if is_correct:
        feedback = f"✅ Correct!\n\n{mcq.explanation}"
    else:
        feedback = (
            f"❌ Not quite. The correct answer was **{mcq.correct_answer}**.\n\n{mcq.explanation}"
        )
    await cl.Message(content=feedback).send()


async def render_unknown(response: OrchestratorResponse) -> None:
    await cl.Message(content=response.message).send()
