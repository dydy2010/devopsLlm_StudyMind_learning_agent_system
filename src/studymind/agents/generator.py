"""
Generator Agent — SM-020, SM-021, SM-022
Owner: Semrawit Haile

Produces learning artefacts: Mermaid mind maps, and concept summary cards.
"""

# from studymind.core.llm_client import llm_call
# from studymind.core.schemas import AnalyzerOutput, ConceptCard, MindMapOutput
# from studymind.prompts import generator as prompts
from studymind.core.schemas import AnalyzerOutput, ConceptCard, MindMapOutput

from .base import BaseAgent


class GeneratorAgent(BaseAgent):
    """Generates mind maps and concept cards from analysed context."""

    def generate_mindmap(self, analyzer_output: AnalyzerOutput) -> MindMapOutput:
        """
        Generate a Mermaid mind map for the given topic.

        Args:
            analyzer_output: Structured context from the AnalyzerAgent.

        Returns:
            MindMapOutput containing valid Mermaid source and topic.
        """
        # TODO(Semrawit): implement mind map generation
        raise NotImplementedError

    def generate_concept_card(
        self,
        concept: str,
        analyzer_output: AnalyzerOutput,
    ) -> ConceptCard:
        """
        Generate a concept summary card.

        Args:
            concept: The specific concept to explain.
            analyzer_output: Structured context from the AnalyzerAgent.

        Returns:
            ConceptCard with description, code example, and related concepts.
        """
        # TODO(Semrawit): implement concept card generation
        raise NotImplementedError

    def run(self, *args, **kwargs):
        """GeneratorAgent does not use a generic run; call specific methods."""
        raise NotImplementedError
