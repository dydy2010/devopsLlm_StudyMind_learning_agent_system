"""
Chat interface — SM-001
Owner: Robin Girardin

Handles the conversational interaction between the user and the Orchestrator.
"""

# import streamlit as st
from studymind.core.session_state import SessionState


def render_chat(session: SessionState) -> None:
    """
    Render the chat UI and process user messages via the OrchestratorAgent.

    Args:
        session: Current SessionState (used by the orchestrator for context).
    """
    # TODO(Robin): implement chat interface
    raise NotImplementedError
