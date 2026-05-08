from datetime import date
from pathlib import Path

import chainlit as cl
from studyming.core.schema import (
    UserIntent,
)

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.session_state import SessionState
from studymind.frontend.chat_settings import chat_settings
from studymind.frontend.starters import set_starters

set_starters()  # Define Starters Options

ORCHESTRATOR_KEY = "orchestrator"
SESSION_STATE_KEY = "session_state"

SESSION_DIR = Path(__file__).resolve().parents[3] / "data" / "sessions"


async def stream_response(stream) -> str:
    """Stream tokens from an async generator to a Chainlit message."""
    msg = cl.Message(content="")
    await msg.send()

    async for token in stream:
        await msg.stream_token(token)

    await msg.update()
    return msg.content  # Return final content if needed


@cl.on_message  # this function will be called every time a user inputs a message in the UI
async def main(message: cl.Message):
    """
    This function is called every time a user inputs a message in the UI.
    It sends back an intermediate response from the tool, followed by the final answer.

    Args:
        message: The user's message.

    Returns:
        None.
    """
    orchestrator = cl.user_session.get(ORCHESTRATOR_KEY)
    session_state = cl.user_session.get(SESSION_STATE_KEY)
    client = cl.user_session.get("client")

    if not session_state.is_initialised():
        print("Initializing framework, proficiency level and deadlines")
        await define_framework_and_deadline()
        print(cl.user_session.get(SESSION_STATE_KEY))

    # response added to session conversation
    response = orchestrator.run(message.content, session=session_state)
    if response.intent == UserIntent.GET_OVEVIEW:
        # Summary is a message
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token
    elif response.intent == UserIntent.EXPLAIN_CONCEPT:
        # Concept card is a message
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token
    elif response.intent == UserIntent.GENERATE_MINDMAP:
        # TODO: create small MindMap rendering tool
        stream = client.chat(messages=session_state.conversation_history, stream=True)
        await stream_response(stream)  # send stream of token
    elif response.intent == UserIntent.PRACTICE_MCQ:
        # TODO: create small MCQ rendering tool
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token
    elif response.intent == UserIntent.CHECK_PROGRESS:
        # Week areas are part of the message
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token
    elif response.intent == UserIntent.SCHEDULE_SESSION:
        # TODO: create small MCQ rendering tool
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token
    else:
        stream = client.chat(
            messages=session_state.conversation_history, stream=True
        )
        await stream_response(stream)  # send stream of token


@cl.on_chat_start
async def on_chat_start():
    """
    This function is called every time a new chat session is created.
    It instantiate the orchestrator.

    Args:
        None.

    Returns:
        None.
    """
    print("A new chat session has started!")

    orchestrator = OrchestratorAgent()
    cl.user_session.set(ORCHESTRATOR_KEY, orchestrator)

    # TODO: Implement chat session persistence
    session_state = SessionState()  # Blank session state
    cl.user_session.set(SESSION_STATE_KEY, session_state)

    settings = await chat_settings()
    client = StudyMindLLMClient(
        provider=settings["provider"],
        model_name=settings["model"],
        api_key=settings["api_key"]
    )
    cl.user_session.set("client", client)


async def define_framework_and_deadline():
    framework = ""
    while not framework.strip():
        text_set = await cl.AskUserMessage(
            content="Please enter the framework that you wish to learn:", timeout=120
        ).send()
        framework = text_set["output"] if text_set else ""
        if not framework.strip():
            await cl.Message(content="Framework name cannot be empty. Please try again.").send()
    cl.user_session.set("framework", framework)  # Store result

    level = ""
    while not level.strip():
        text_set = await cl.AskUserMessage(
            content="Which level of proficiency do you wish to achieve (beginner/intermediate/advanced)?",
            timeout=120
        ).send()
        level = text_set["output"]
        if level.strip() is None:
            await cl.Message(
                content="Proficiency level cannot be empty. Please try again."
            ).send()
        if level.strip().lower() not in [
            "beginner", "intermediate", "advanced"
        ]:
            await cl.Message(content="Please, choose a valid option").send()

    deadline_date: date | None = None
    res = await cl.AskUserMessage(
        content="Enter your target deadline (YYYY-MM-DD):",
        timeout=120,
    ).send()
    deadline_str = (res or {}).get("output", "").strip()
    try:
        deadline_date = date.fromisoformat(deadline_str)
        if deadline_date < date.today():
            await cl.Message(content="⚠️ Deadline must be in the future. Try again.").send()
            deadline_date = None
    except ValueError:
        await cl.Message(
            content=f"⚠️ `{deadline_str}` is not a valid YYYY-MM-DD date. Try again."
        ).send()
    cl.user_session.set("deadline", deadline_date.isoformat())  # store result


@cl.on_settings_edit
async def on_settings_update(settings):
    current_provider = cl.user_session.get("provider")
    new_provider = settings["provider"]

    if current_provider != new_provider:
        settings = await chat_settings(provider=new_provider)
        # Update the client with the provider 
        new_client = StudyMindLLMClient(
            provider=settings["provider"],
            model_name=settings["model"],
            api_key=settings["api_key"]
        )
        cl.user_session.set("client", new_client)
