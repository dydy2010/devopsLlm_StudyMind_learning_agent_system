import asyncio

import chainlit as cl

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.exceptions import AgentError
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.schemas import OrchestratorResponse, UserIntent
from studymind.core.session_state import SessionState
from studymind.frontend.renderers import mermaid_to_html, stream_response

_STREAMING_INTENT = {UserIntent.GET_OVERVIEW, UserIntent.EXPLAIN_CONCEPT}


async def route(
        user_message: str,
        session: SessionState,
        client: StudyMindLLMClient,
        orchestrator: OrchestratorAgent
):
    """Mirror the orchestrator's routing with cl.Step visibility."""

    # Classify intent first so we can label steps accurately
    intent = orchestrator.classify_intent(user_message)

    async with cl.Step(name="🧠 Orchestrator", type="run") as orch_step:
        orch_step.input = user_message

        if intent == UserIntent.GENERATE_MINDMAP:
            response = await _run_mindmap_pipeline(
                user_message,
                session,
                orchestrator
            )
            if response is None:
                return None  # error already shown to user

        elif intent in (UserIntent.GET_OVERVIEW, UserIntent.EXPLAIN_CONCEPT):
            response = await _run_analyzer_pipeline(
                user_message,
                session,
                intent,
                orchestrator,
            )

        elif intent == UserIntent.SCHEDULE_SESSION:
            response = await _run_scheduler_pipeline(
                user_message,
                session,
                orchestrator,
            )

        elif intent == UserIntent.CHECK_PROGRESS:
            response = await _run_progress_pipeline(
                user_message,
                session,
                orchestrator
            )

        else:
            # Lightweight intents (exam CRUD, unknown) — no sub-agent steps needed
            async with cl.Step(name="⚙️ Processing", type="tool") as step:
                step.input = user_message
                response = await asyncio.to_thread(
                    orchestrator.run, user_message, session
                )
                step.output = response.message

        orch_step.output = f"Intent: {response.intent.value}"

    await _render_response(response, client, session)


async def _run_analyzer_pipeline(
    user_message: str,
    session: SessionState,
    intent: UserIntent,
    orchestrator: OrchestratorAgent,
):
    async with cl.Step(name="🔍 Analyzer", type="retrieval") as step:
        step.input = user_message
        response = await asyncio.to_thread(
            orchestrator.run,
            user_message,
            session
        )
        # truncate long summaries in step view
        step.output = response.message[:200]

    return response


async def _run_mindmap_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="🔍 Analyzer", type="retrieval") as step:
        step.input = user_message
        analysed = await asyncio.to_thread(orchestrator.analyzer.run, user_message)
        step.output = analysed.summary

    async with cl.Step(name="🗺️ MindMap Generator", type="llm") as step:
        step.input = analysed.topic
        try:
            mindmap = await asyncio.to_thread(
                orchestrator.generator.generate_mindmap, analysed
            )
            step.output = f"Generated mindmap for {mindmap.topic}"
        except AgentError as e:
            step.output = f"❌ Failed: {e}"
            await cl.Message(
                content="⚠️ The mind map could not be generated. Please try again."
            ).send()
            return None

    # Manually assemble the response so orchestrator.run() is never called
    session.update_topics_covered(analysed.topic)
    response = OrchestratorResponse(
        intent=UserIntent.GENERATE_MINDMAP,
        message=f"Generated a mind map for {mindmap.topic}.",
        mindmap=mindmap,
    )
    session.add_conversation_turn(
        user_message, response.message, response.intent
    )
    return response


async def _run_scheduler_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="📅 Scheduler", type="tool") as step:
        step.input = (
            f"Framework: {session.framework}, Deadline: {session.deadline}"
        )
        response = await asyncio.to_thread(orchestrator.run, user_message, session)
        n = len(response.learning_plan.sessions) if response.learning_plan else 0
        step.output = f"Planned {n} session(s)"

    return response


async def _run_progress_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="📊 Progress Tracker", type="tool") as step:
        step.input = f"Topics covered: {len(session.topics_covered)}"
        response = await asyncio.to_thread(orchestrator.run, user_message, session)
        step.output = response.message[:200]

    return response


async def _render_response(
    response,
    client: StudyMindLLMClient,
    session,
):
    """Route the OrchestratorResponse to the right Chainlit element."""

    if response.intent == UserIntent.GENERATE_MINDMAP and response.mindmap:

        msg = cl.Message(content=response.message)
        msg.elements = [
            cl.Text(
                name="mindmap",
                content=mermaid_to_html(response.mindmap.mermaid_source),
                display="inline",
                language="html",
            )
        ]
        await msg.send()

    elif response.intent in _STREAMING_INTENT:
        # LLM-Generated content to stream
        stream = client.async_chat(
            session.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token

    else:
        # Markdown tables, progress reports, plain text — all render natively
        await cl.Message(content=response.message).send()
