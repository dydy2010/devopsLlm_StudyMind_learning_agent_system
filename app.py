from pathlib import Path

import chainlit as cl

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.config import settings as pipeline_settings
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.session_state import SessionState
from studymind.frontend.chat_settings import get_chat_settings
from studymind.frontend.onboarding import onboarding
from studymind.frontend.renderers import stream_string
from studymind.frontend.route import route
from studymind.frontend.starters import _STARTER_MESSAGE, set_starters
from studymind.rag.retriever import retrieve

set_starters()  # Define Starters Options

SESSION_DIR = Path(__file__).resolve().parents[3] / "data" / "sessions"

def _prewarm_rag() -> None:
   """Eagerly load embedding model, cross-encoder, and BM25 index at startup."""
   try:
       print("🔥 Pre-warming RAG pipeline (embedding + cross-encoder + BM25)...")
       _ = retrieve("prewarm", top_k=1)
       print("✅ RAG pipeline ready.")
   except Exception as exc:
       print("⚠️ RAG pre-warm skipped (store may be empty): %s", exc)

_prewarm_rag()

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
        introduction_msg = (
            "Hi there! I'm StudyMind AI, your personal learning assistant. "
            "Before starting the learning journey,"
            "let me ask you a few questions so that I can calibrate the system."
        )
        await stream_string(introduction_msg)
        cl.user_session.set("pending_message", message.content)
        print("Initializing framework, proficiency level and deadlines")
        await onboarding(session_state)

        pending = cl.user_session.get("pending_message")
        if pending and pending in _STARTER_MESSAGE:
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

    # Set the chat settings — default to .env values
    chat_settings = await get_chat_settings(
        provider=pipeline_settings.llm_provider,
        model=pipeline_settings.llm_model,
    )
    pipeline_settings.llm_provider = chat_settings["provider"]
    pipeline_settings.llm_model = chat_settings["model"]
    api_key = chat_settings["api_key"]
    if chat_settings["provider"] == "anthropic":
        pipeline_settings.anthropic_api_key = api_key
    elif chat_settings["provider"] == "openai":
        pipeline_settings.openai_api_key = api_key
    elif chat_settings["provider"] == "google":
        pipeline_settings.gemini_api_key = api_key
    elif chat_settings["provider"] == "ollama-cloud":
        pipeline_settings.ollama_api_key = api_key
    else:
        pipeline_settings.ollama_api_key = api_key

    session_state.provider = chat_settings["provider"]
    client = StudyMindLLMClient(
        provider=chat_settings["provider"],
        model_name=chat_settings["model"],
    )
    orchestrator = OrchestratorAgent(
        llm_client=client
    )
    cl.user_session.set("orchestrator", orchestrator)

    cl.user_session.set("client", client)
    cl.user_session.set("onboarded", False)


@cl.on_settings_edit
async def on_settings_update(new_settings):
    """Re-actualize the client parameter whenever
    they are modified."""
    current_provider = cl.user_session.get("provider")
    new_provider = new_settings["provider"]

    if current_provider != new_provider:
        new_settings = await get_chat_settings(
            provider=new_provider,
            model=new_settings.get("model"),
        )

        # Update the client with the provider
        new_client = StudyMindLLMClient(
            provider=new_settings["provider"],
            model_name=new_settings["model"],
        )
        cl.user_session.set("client", new_client)
