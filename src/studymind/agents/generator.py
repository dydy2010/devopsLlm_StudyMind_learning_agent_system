"""
Generator Agent — SM-020, SM-021, SM-022
Owner: Semrawit Haile

Produces learning artefacts: Mermaid mind maps, concept summary cards, and MCQs.

generate_mindmap() is the primary entry point for SM-020.  It calls the LLM,
validates that the response is a well-formed Mermaid mindmap block, retries
once on malformed output, then raises AgentError if still invalid.

generate_concept_card() implements SM-021.  It asks the LLM to produce a
five-section card (Definition / When to Use / Key API / Code / Pitfall),
parses the response into a ConceptCard, and retries once on failure.

generate_mcqs() implements SM-022.  It requests a JSON array of MCQs from the
LLM (calibrated to the learner's level), parses and validates each element,
and retries once if the JSON is malformed.
"""

from __future__ import annotations

import json
import logging
import re

from studymind.core.config import settings
from studymind.core.exceptions import AgentError
from studymind.core.schemas import MCQ, AnalyzerOutput, ConceptCard, MindMapOutput
from studymind.core.session_state import SessionState
from studymind.prompts import generator as prompts

from .base import BaseAgent

logger = logging.getLogger(__name__)


_API_KEY_FOR_PROVIDER: dict[str, str] = {
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "ollama-local": "ollama_api_key",
    "ollama-cloud": "ollama_api_key",
    "google": "gemini_api_key",
}


def _llm_call(prompt: str, *, system: str = "", temperature: float = 0.3) -> str:
    """Thin wrapper around StudyMindLLMClient for single-turn text completions.

    Respects settings.llm_provider and settings.llm_model so this module stays
    provider-agnostic. Joins streamed chunks into a single string.

    The StudyMindLLMClient import is deferred until call time because
    llm_client.py imports ollama at module top, which is an optional dependency.
    Lazy importing keeps generator.py importable in environments where ollama is
    absent (CI, unit tests with mocks).
    """
    from studymind.core.llm_client import StudyMindLLMClient

    provider = settings.llm_provider
    api_key_attr = _API_KEY_FOR_PROVIDER.get(provider, "anthropic_api_key")
    api_key = getattr(settings, api_key_attr, None) or ""

    client = StudyMindLLMClient(
        provider=provider,
        model_name=settings.llm_model,
        api_key=api_key,
    )

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    return "".join(
        chunk if isinstance(chunk, str) else chunk.get("content", "")
        for chunk in client.chat(messages, stream=False)
    )


# ── Mermaid helpers ────────────────────────────────────────────────────────────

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


# ── Concept-card helpers ───────────────────────────────────────────────────────

# The five required section names in the concept-card output.
_CONCEPT_CARD_SECTIONS = ("Definition", "When to Use", "Key API", "Code", "Pitfall")

# Regex to strip a fenced Python code block from the Code section.
_CODE_FENCE_RE = re.compile(r"```(?:python)?\s*\n?(.*?)```", re.DOTALL | re.IGNORECASE)


def _parse_concept_card(raw: str, concept: str) -> ConceptCard | None:
    """Parse an LLM response into a ConceptCard.

    Expects the five labeled sections produced by CONCEPT_CARD_SYSTEM:
    ## Definition / ## When to Use / ## Key API / ## Code / ## Pitfall.

    Returns None if any section is missing or empty.
    """
    # Split on "## " to get the sections as (header, body) pairs.
    parts = re.split(r"^##\s+", raw, flags=re.MULTILINE)
    sections: dict[str, str] = {}
    for part in parts[1:]:  # parts[0] is any text before the first ##
        header, _, body = part.partition("\n")
        sections[header.strip()] = body.strip()

    # Every section must be present and non-empty.
    for name in _CONCEPT_CARD_SECTIONS:
        if not sections.get(name):
            logger.debug("_parse_concept_card: missing section %r", name)
            return None

    # Extract the raw code snippet from the fenced Code block.
    code_body = sections["Code"]
    code_match = _CODE_FENCE_RE.search(code_body)
    code_example = code_match.group(1).strip() if code_match else code_body

    return ConceptCard(
        concept=concept,
        definition=sections["Definition"],
        when_to_use=sections["When to Use"],
        key_api=sections["Key API"],
        code_example=code_example,
        pitfall=sections["Pitfall"],
    )


# ── MCQ helpers ───────────────────────────────────────────────────────────────

_VALID_ANSWERS = frozenset({"A", "B", "C", "D"})
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)```", re.DOTALL | re.IGNORECASE)


def _parse_mcqs(raw: str) -> list[MCQ] | None:
    """Parse an LLM response into a list of MCQ objects.

    The LLM is instructed to return a bare JSON array, but may wrap it in a
    markdown fence. Strips fences, parses JSON, validates structure, and
    constructs MCQ instances.

    Returns None on any parse or validation error.
    """
    text = raw.strip()
    # Strip optional markdown fences.
    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        items = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.debug("_parse_mcqs: JSON decode failed — %s", exc)
        return None

    if not isinstance(items, list) or not items:
        return None

    mcqs: list[MCQ] = []
    for item in items:
        if not isinstance(item, dict):
            return None
        question = item.get("question", "")
        choices = item.get("choices", {})
        correct = item.get("correct_answer", "")
        explanation = item.get("explanation", "")

        if not question or not explanation:
            return None
        if not isinstance(choices, dict) or set(choices) != _VALID_ANSWERS:
            return None
        if correct not in _VALID_ANSWERS:
            return None

        mcqs.append(
            MCQ(
                question=question,
                choices=choices,
                correct_answer=correct,
                explanation=explanation,
            )
        )

    return mcqs if mcqs else None


# ── Agent ─────────────────────────────────────────────────────────────────────


class GeneratorAgent(BaseAgent):
    """Generates mind maps, concept cards, and MCQs from analysed context."""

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
        Generate a five-section concept card for the given concept.

        Sections: Definition / When to Use / Key API / Code / Pitfall.
        Retries once with a correction suffix if the first response is missing
        any section, then raises AgentError.

        Args:
            concept: The specific concept to explain (e.g. "autograd").
            analyzer_output: Structured context from AnalyzerAgent.

        Returns:
            ConceptCard with all five sections populated.

        Raises:
            AgentError: If the LLM fails to produce a valid card after one retry.
        """
        user_prompt = prompts.CONCEPT_CARD_USER_TEMPLATE.format(
            concept=concept,
            summary=analyzer_output.summary,
        )

        # --- First attempt ---
        raw = _llm_call(user_prompt, system=prompts.CONCEPT_CARD_SYSTEM, temperature=0.3)
        card = _parse_concept_card(raw, concept)

        if card is not None:
            return card

        # --- Single retry ---
        retry_prompt = user_prompt + prompts.CONCEPT_CARD_RETRY_SUFFIX
        raw = _llm_call(retry_prompt, system=prompts.CONCEPT_CARD_SYSTEM, temperature=0.1)
        card = _parse_concept_card(raw, concept)

        if card is not None:
            return card

        raise AgentError(
            f"GeneratorAgent failed to produce a valid concept card for "
            f"'{concept}' after 1 retry. "
            f"Last raw response (first 300 chars): {raw[:300]!r}"
        )

    def generate_mcqs(
        self,
        analyzer_output: AnalyzerOutput,
        session: SessionState,
        *,
        n: int = 5,
    ) -> list[MCQ]:
        """
        Generate multiple-choice questions for the given topic.

        The difficulty is calibrated to session.target_level. Retries once with
        a correction suffix if the JSON response is malformed, then raises
        AgentError.

        Args:
            analyzer_output: Structured context from AnalyzerAgent.
            session: Current SessionState (used for target_level).
            n: Number of MCQs to generate (default 5).

        Returns:
            list[MCQ] of length n (or as many as the LLM produced).

        Raises:
            AgentError: If the LLM fails to return valid MCQs after one retry.
        """
        user_prompt = prompts.MCQ_USER_TEMPLATE.format(
            n=n,
            topic=analyzer_output.topic,
            level=session.target_level,
            summary=analyzer_output.summary,
        )

        # --- First attempt ---
        raw = _llm_call(user_prompt, system=prompts.MCQ_SYSTEM, temperature=0.5)
        mcqs = _parse_mcqs(raw)

        if mcqs:
            return mcqs

        # --- Single retry ---
        retry_prompt = user_prompt + prompts.MCQ_RETRY_SUFFIX
        raw = _llm_call(retry_prompt, system=prompts.MCQ_SYSTEM, temperature=0.3)
        mcqs = _parse_mcqs(raw)

        if mcqs:
            return mcqs

        raise AgentError(
            f"GeneratorAgent failed to produce valid MCQs for "
            f"topic '{analyzer_output.topic}' after 1 retry. "
            f"Last raw response (first 300 chars): {raw[:300]!r}"
        )

    def run(self, *args, **kwargs):
        """GeneratorAgent does not use a generic run; call specific methods."""
        raise NotImplementedError
