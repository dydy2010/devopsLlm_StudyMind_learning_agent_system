from pathlib import Path

import chainlit as cl

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.session_state import SessionState
from studymind.frontend.chat_settings import chat_settings
from studymind.frontend.onboarding import onboarding
from studymind.frontend.route import route
from studymind.frontend.starters import set_starters

set_starters()  # Define Starters Options

SESSION_DIR = Path(__file__).resolve().parents[3] / "data" / "sessions"


@cl.on_message  # this function will be called every time a user inputs a message in the UI
async def main(message: cl.Message):
    """
    This function is called every time a user inputs a message in the UI.
    It sends back an intermediate response from the tool,
    followed by the final answer.

    Args:
        message: The user's message.

    Returns:
        None.
    """
    orchestrator = cl.user_session.get("orchestrator")
    session_state = cl.user_session.get("session_state")
    client = cl.user_session.get("client")
    onboarded = cl.user_session.get("onboarded")

    if not onboarded:
        cl.user_session.set("pending_message", message.content)
        print("Initializing framework, proficiency level and deadlines")
        await onboarding(session_state)

        pending = cl.user_session.get("pending_message")
        if pending:
            cl.user_session.set("pending_message", None)
            await route(
                user_message=pending,
                session=session_state,
                client=client,
                orchestrator=orchestrator,
            )
        return  # Wait for the next user message

    await route(
        user_message=message.content,
        session=session_state,
        client=client,
        orchestrator=orchestrator,
    )


@cl.on_chat_start
async def on_chat_start():
    """
    This function is called every time a new chat session is created.
    It instantiate the orchestrator.
    """
    print("A new chat session has started!")
    # TODO: Implement chat session persistence
    session_state = SessionState()  # Blank session state
    cl.user_session.set("session_state", session_state)

    settings = await chat_settings()
    client = StudyMindLLMClient(
        provider=settings["provider"],
        model_name=settings["model"],
        api_key=settings["api_key"]
    )
    orchestrator = OrchestratorAgent(
        llm_client=client
    )
    cl.user_session.set("orchestrator", orchestrator)

    cl.user_session.set("client", client)
    cl.user_session.set("onboarded", False)


@cl.on_settings_edit
async def on_settings_update(settings):
    """Re-actualize the client parameter whenever
    they are modified."""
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
