import asyncio

import chainlit as cl

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.exceptions import AgentError
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.schemas import OrchestratorResponse, UserIntent
from studymind.core.session_state import SessionState
from studymind.frontend.renderers import (
    render_concept_card,
    render_mcq,
    render_mindmap_as_image,
    stream_response,
    stream_string,
    sync_to_async_gen,
)

_STREAMING_INTENT = {UserIntent.SCHEDULE_SESSION, UserIntent.CHECK_PROGRESS}


async def route(
        user_message: str,
        session: SessionState,
        client: StudyMindLLMClient,
        orchestrator: OrchestratorAgent
):
    """Mirror the orchestrator's routing with cl.Step visibility."""

    # Classify intent first so we can label steps accurately
    intent = orchestrator.classify_intent(user_message)

    async with cl.Step(name="🧠 Orchestrator", type="run", default_open=True) as orch_step:
        orch_step.input = user_message

        if intent == UserIntent.GENERATE_MINDMAP:
            response = await _run_mindmap_pipeline(
                user_message,
                session,
                orchestrator
            )
            if response is None:
                return None  # error already shown to user

        elif intent == UserIntent.EXPLAIN_CONCEPT:
            response = await _run_concept_pipeline(
                user_message,
                session,
                orchestrator
            )
            if response is None:
                return None

        elif intent == UserIntent.PRACTICE_MCQ:
            response = await _run_mcq_pipeline(
                user_message,
                session,
                orchestrator
            )
            if response is None:
                return None

        elif intent == UserIntent.GET_OVERVIEW:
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

        elif intent == UserIntent.REGISTER_EXAM:
            response = await _run_register_exam_pipeline()

        elif intent == UserIntent.LIST_EXAMS:
            response = await _run_list_exam_pipeline()

        elif intent == UserIntent.REMOVE_EXAM:
            response = await _run_remove_exam_pipeline()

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
    async with cl.Step(name="🔍 Analyzer", type="retrieval", default_open=True) as step:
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
    async with cl.Step(name="🔍 Analyzer", type="retrieval", default_open=True) as step:
        step.input = user_message
        analysed = await asyncio.to_thread(orchestrator.analyzer.run, user_message, session)
        if analysed.is_in_scope:
            step.output = analysed.summary
        else:
            step.output = "No relevant information in context of knowledge base."
            await cl.Message(
                content=analysed.summary,
                author="StudyMind AI"
            ).send()
            return None

    async with cl.Step(name="🗺️ MindMap Generator", type="llm", default_open=True) as step:
        step.input = analysed.topic
        try:
            mindmap = await asyncio.to_thread(
                orchestrator.generator.generate_mindmap, analysed
            )
            step.output = f"Generated mindmap for {mindmap.topic}"
        except AgentError as e:
            step.output = f"❌ Failed: {e}"
            await cl.Message(
                content="⚠️ The mind map could not be generated. Please try again.",
                author="StudyMind AI"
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


async def _run_concept_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="🔍 Analyzer", type="retrieval", default_open=True) as step:
        step.input = user_message
        analysed = await asyncio.to_thread(orchestrator.analyzer.run, user_message, session)
        if analysed.is_in_scope:
            step.output = analysed.summary
        else:
            step.output = "No relevant information in context of knowledge base."
            await cl.Message(
                content=analysed.summary,
                author="StudyMind AI"
            ).send()
            return None

    async with cl.Step(name="📘 Generating Concept Card", default_open=True) as step:
        step.input = analysed.topic
        card = await asyncio.to_thread(
            orchestrator.generator.generate_concept_card, user_message, analysed
        )

    # Manually assemble the response so orchestrator.run() is never called
    session.update_topics_covered(analysed.topic)
    response = OrchestratorResponse(
        intent=UserIntent.EXPLAIN_CONCEPT,
        message=f"Prepared a concept card for {card.concept}.",
        concept_card=card
    )
    session.add_conversation_turn(
        user_message, response.message, response.intent
    )
    return response



async def _run_mcq_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="🔍 Analyzer", type="retrieval", default_open=True) as step:
        step.input = user_message
        analysed = await asyncio.to_thread(orchestrator.analyzer.run, user_message, session)
        if analysed.is_in_scope:
            step.output = analysed.summary
        else:
            step.output = "No relevant information in context of knowledge base."
            await cl.Message(
                content=analysed.summary,
                author="StudyMind AI"
            ).send()
            return None

    async with cl.Step(name="📝 Generating MCQ", default_open=True) as step:
        step.input = analysed.topic
        mcqs = await asyncio.to_thread(
            orchestrator.generator.generate_mcqs, analysed, session
        )

    # Manually assemble the response so orchestrator.run() is never called
    session.update_topics_covered(analysed.topic)
    response = OrchestratorResponse(
        intent=UserIntent.PRACTICE_MCQ,
        message=f"Generated {len(mcqs)} practice questions for {analysed.topic}.",
        mcqs=mcqs
    )
    session.add_conversation_turn(
        user_message, response.message, response.intent
    )
    return response

async def _run_remove_exam_pipeline():
    raise NotImplementedError()


async def _run_list_exam_pipeline():
    raise NotImplementedError()

async def _run_register_exam_pipeline():
    raise NotImplementedError()

async def _run_scheduler_pipeline(
    user_message: str,
    session: SessionState,
    orchestrator: OrchestratorAgent
):
    async with cl.Step(name="📅 Scheduler", type="tool", default_open=True) as step:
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
    async with cl.Step(name="📊 Progress Tracker", type="tool", default_open=True) as step:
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
        await render_mindmap_as_image(response)

    elif response.intent == UserIntent.GET_OVERVIEW:
        # Print summary as if it was generated on the fly.
        await stream_string(response.message)

    elif response.intent == UserIntent.EXPLAIN_CONCEPT:
        card_string = render_concept_card(response)
        await stream_string(response.message + card_string)

    elif response.intent == UserIntent.PRACTICE_MCQ:
        await stream_string(response.message)
        await render_mcq(response)

    elif response.intent == UserIntent.SCHEDULE_SESSION:
        await stream_string(response.message)

    elif response.intent == UserIntent.CHECK_PROGRESS:
        await stream_string(response.message)

    else:
        # unkown user intent - main model handles the response.
        sync_stream = client.chat(session.conversation_history)
        await stream_response(sync_to_async_gen(sync_stream))
