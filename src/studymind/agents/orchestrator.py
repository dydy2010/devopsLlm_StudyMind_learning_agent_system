"""
Orchestrator Agent — SM-030, SM-031
Owner: Dongyuan Gao

Routes user messages to the appropriate agent and assembles the final
OrchestratorResponse for the frontend.
"""

# from studymind.core.llm_client import llm_call
# from studymind.core.schemas import OrchestratorResponse, UserIntent
from studymind.core.schemas import OrchestratorResponse
from studymind.core.session_state import SessionState

from .base import BaseAgent


class OrchestratorAgent(BaseAgent):
    """Classifies user intent and delegates to specialised agents."""

    def run(self, user_message: str, session: SessionState) -> OrchestratorResponse:
        """
        Classify intent and route to the correct agent pipeline.

        Args:
            user_message: Raw text from the user.
            session: Current SessionState (framework, deadline, progress, etc.).

        Returns:
            OrchestratorResponse with the reply and any artefacts (mindmap, etc.).
        """
        # TODO(Dongyuan): implement intent classification + agent routing
        raise NotImplementedError
