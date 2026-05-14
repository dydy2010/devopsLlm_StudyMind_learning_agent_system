"""Artefact → Chainlit UI renderers."""

from __future__ import annotations

import re

import chainlit as cl

from studymind.core.schemas import (
    MCQ,
    ConceptCard,
    LearningPlan,
    OrchestratorResponse,
)


async def stream_response(stream) -> cl.Message:
    """Stream tokens from an async generator to a Chainlit message."""
    msg = cl.Message(content="")
    await msg.send()

    async for token in stream:
        await msg.stream_token(token)

    msg.update()
    return msg


async def render_overview(response: OrchestratorResponse) -> None:
    await cl.Message(content=response.message).send()


def mermaid_to_html(mermaid_snippet: str) -> str:
    """A helper function that takes a mermaid markdown code and
    output a mermaid HTML snippet for plug-and-play use with Chainlit.

    Args:
        mermaid_snippet (str): a mermaid fenced code block ```mermaid ```
            with valid mermaid mindmap code.

    Returns:
        html_string (str): a HTML string rendering the mermaid code."""
    # Strip the ```mermaid ... ``` fences if present
    clean = re.sub(
        r"^```mermaid\s*|```$",
        "",
        mermaid_snippet.strip(),
        flags=re.MULTILINE).strip()

    # Placeholder in case mindmap has issue.
    if not clean or not clean.startswith("mindmap"):
        return """
<html>
<body style="background: #fff8f0; padding: 1rem; font-family: sans-serif; border-left: 4px solid #f97316;">
  <p style="margin:0; color: #c2410c;">
    ⚠️ The mind map could not be generated. Please try again or rephrase your request.
  </p>
</body>
</html>
"""

    return f"""
<html>
<head>
  <script type="module">
    import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
    mermaid.initialize({{ startOnLoad: true, theme: 'default' }});
  </script>
</head>
<body style="background:white; padding: 1rem;">
  <div class="mermaid">
{clean}
  </div>
</body>
</html>
"""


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
