"""Artefact → Chainlit UI renderers."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from collections.abc import AsyncIterator

import chainlit as cl
import mermaid as md
from mermaid.graph import Graph

from studymind.core.schemas import (
    LearningPlan,
    OrchestratorResponse,
)


async def sync_to_async_gen(sync_gen) -> AsyncIterator[str]:
    """Wrap a synchronous generator for use with async for."""
    loop = asyncio.get_event_loop()
    sentinel = object()

    def next_item():
        return next(sync_gen, sentinel)

    while True:
        item = await loop.run_in_executor(None, next_item)
        if item is sentinel:
            break
        yield item


async def stream_string(text: str, delay: float = 0.02):
    """Stream a pre-existing string token by token."""
    msg = cl.Message(content="")
    await msg.send()

    for char in text:
        await msg.stream_token(char)
        await asyncio.sleep(delay)  # Controls streaming speed

    await msg.update()
    return msg


async def stream_response(stream) -> cl.Message:
    """Stream tokens from an async generator to a Chainlit message."""
    msg = cl.Message(content="")
    await msg.send()

    async for token in stream:
        await msg.stream_token(token)

    msg.update()
    return msg


async def render_mindmap_as_image(response: OrchestratorResponse) -> None:
    raw = response.mindmap.mermaid_source
    
    # Strip fences if present
    clean = re.sub(r"^```mermaid\s*|```$", "", raw.strip(), flags=re.MULTILINE).strip()

    try:
        graph = Graph("mindmap", clean)
        diagram = md.Mermaid(graph)
    except Exception:
        await cl.Message(
            content=(
                "Sorry, some wrong happened during the mindmap rendering. "
                "Please, try again!"
            )
        )

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        tmp_path = f.name

    diagram.to_png(tmp_path)  # renders via headless browser

    await cl.Message(
        content=response.message,
        elements=[
            cl.Image(name="mindmap", path=tmp_path, display="inline", size="large")
        ]
    ).send()

    os.unlink(tmp_path)  # clean up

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

def render_concept_card(response) -> str:
    card = response.card
    card_string = f"""\

    ## Definition
    {card.definition}

    ## When to Use
    {card.when_to_use}

    ## Key API
    {card.key_api}

    ## Code
    {card.code_example}

    ## Pitfall
    {card.pitfall}
    """
    return card_string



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



async def render_mcq(response: OrchestratorResponse) -> None:
    mcq = response.mcqs

    # Format the question + choices as a nice markdown block
    content = f"### {mcq.question}\n\n"
    for letter, text in mcq.choices.items():
        content += f"**{letter}.** {text}\n\n"

    # Build one action button per choice
    actions = [
        cl.Action(
            name="mcq_answer",
            value=letter,
            label=f"{letter}. {text}",
        )
        for letter, text in mcq.choices.items()
    ]

    # Ask the user to pick one
    response = await cl.AskActionMessage(
        content=content,
        actions=actions,
        timeout=120,
    ).send()

    if response is None:
        await cl.Message(content="⏰ Time's up! No answer was selected.").send()
        return None

    chosen = response["value"]
    is_correct = chosen == mcq.correct_answer

    if is_correct:
        await cl.Message(
            content=f"✅ **Correct!** Well done.\n\n💡 {mcq.explanation}"
        ).send()
    else:
        await cl.Message(
            content=(
                f"❌ **Incorrect.** You chose **{chosen}**.\n\n"
                f"The correct answer is **{mcq.correct_answer}: {mcq.choices[mcq.correct_answer]}**.\n\n"
                f"💡 {mcq.explanation}"
            )
        ).send()


async def render_unknown(response: OrchestratorResponse) -> None:
    await cl.Message(content=response.message).send()
