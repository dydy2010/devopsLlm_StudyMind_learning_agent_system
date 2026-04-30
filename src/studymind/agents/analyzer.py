"""
Analyzer Agent — SM-012
Owner: Andrin Kohler

Retrieves relevant documentation chunks via the RAG pipeline and returns
a structured AnalyzerOutput for downstream agents (Generator, Orchestrator).
"""

from studymind.core.schemas import AnalyzerOutput

from .base import BaseAgent


class AnalyzerAgent(BaseAgent):
    """Retrieves and summarises documentation context for a given query."""

    def run(self, query: str) -> AnalyzerOutput:
        """
        Args:
            query: The topic or question to look up (e.g. 'PyTorch optimizers').

        Returns:
            AnalyzerOutput with topic, summary, and source_chunks.

        Raises:
            AgentError: If retrieval returns no chunks.
        """
        # TODO(Andrin): implement retrieval + LLM summarisation
        raise NotImplementedError
