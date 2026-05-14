"""
Generator Agent — SM-020, SM-021, SM-022
Owner: Semrawit Haile

Produces learning artefacts: Mermaid mind maps and concept summary cards.

generate_mindmap() is the primary entry point for SM-020.  It calls the LLM,
validates that the response is a well-formed Mermaid mindmap block, retries
once on malformed output, then raises AgentError if still invalid.
"""

from __future__ import annotations

import re

from studymind.core.exceptions import AgentError
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.schemas import AnalyzerOutput, ConceptCard, MindMapOutput
from studymind.prompts import generator as prompts

from .base import BaseAgent


def _llm_call(prompt: str, *, system: str = "", temperature: float = 0.3) -> str:
    """Thin wrapper around StudyMindLLMClient for single-turn text calls."""
    client = StudyMindLLMClient(
        provider="openai",
        model_name="gpt-4o-mini",
        api_key="",
    )
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return "".join(
        chunk if isinstance(chunk, str) else chunk.get("content", "")
        for chunk in client.chat(messages, stream=False)
    )


# Regex that extracts the content of a fenced ```mermaid … ``` block.
_MERMAID_FENCE_RE = re.compile(
    r"```mermaid\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


def _extract_mermaid(raw: str) -> str | None:
    """
    Pull the diagram source out of a fenced code block.

    Returns the stripped diagram string, or None if no valid fence is found.
    """
    match = _MERMAID_FENCE_RE.search(raw)
    if not match:
        return None
    source = match.group(1).strip()
    # Must start with the mindmap keyword (after optional whitespace).
    if not source.lstrip().startswith("mindmap"):
        return None
    return source


def _validate_mermaid(source: str) -> bool:
    """
    Lightweight structural check — not a full parser, but catches the most
    common LLM failure modes before returning to the caller.

    Rules checked:
    • Contains 'mindmap' keyword.
    • Contains a root(( … )) node.
    • Has at least one child node (indented line after root).
    • No stray triple-backtick fences inside the source.
    """
    if "mindmap" not in source:
        return False
    if not re.search(r"root\s*\(+[^)]+\)+", source):
        return False
    lines = source.splitlines()
    # At least two lines beyond the 'mindmap' header
    non_empty = [line for line in lines if line.strip()]
    if len(non_empty) < 3:  # mindmap + root + at least one child
        return False
    if "```" in source:
        return False
    return True


class GeneratorAgent(BaseAgent):
    """Generates mind maps and concept cards from analysed context."""

    # Default proficiency level used in the prompt when none is provided.
    DEFAULT_LEVEL: str = "beginner"

    def generate_mindmap(
        self,
        analyzer_output: AnalyzerOutput,
        *,
        level: str = DEFAULT_LEVEL,
    ) -> MindMapOutput:
        """
        Generate a Mermaid mindmap for the given topic.

        The method calls the LLM with a prompt that enforces two learning
        questions per node (why important / how it relates).  If the response
        is malformed it retries once with an explicit correction suffix before
        raising AgentError.

        Args:
            analyzer_output: Structured context from AnalyzerAgent.
            level: Learner proficiency — 'beginner' | 'intermediate' | 'advanced'.
                   Passed into the prompt so the LLM can calibrate depth.

        Returns:
            MindMapOutput with a valid Mermaid source string and the topic.

        Raises:
            AgentError: If the LLM returns an invalid Mermaid block after one retry.
        """
        user_prompt = prompts.MINDMAP_USER_TEMPLATE.format(
            topic=analyzer_output.topic,
            summary=analyzer_output.summary,
            level=level,
        )

        # --- First attempt ---
        raw = _llm_call(
            user_prompt,
            system=prompts.MINDMAP_SYSTEM,
            temperature=0.3,
        )
        mermaid_source = _extract_mermaid(raw)

        if mermaid_source and _validate_mermaid(mermaid_source):
            return MindMapOutput(
                mermaid_source=mermaid_source,
                topic=analyzer_output.topic,
            )

        # --- Single retry ---
        retry_prompt = user_prompt + prompts.MINDMAP_RETRY_SUFFIX
        raw = _llm_call(
            retry_prompt,
            system=prompts.MINDMAP_SYSTEM,
            temperature=0.1,  # lower temp → more deterministic formatting
        )
        mermaid_source = _extract_mermaid(raw)

        if mermaid_source and _validate_mermaid(mermaid_source):
            return MindMapOutput(
                mermaid_source=mermaid_source,
                topic=analyzer_output.topic,
            )

        raise AgentError(
            f"GeneratorAgent failed to produce a valid Mermaid mindmap for "
            f"topic '{analyzer_output.topic}' after 1 retry. "
            f"Last raw response (first 300 chars): {raw[:300]!r}"
        )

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
