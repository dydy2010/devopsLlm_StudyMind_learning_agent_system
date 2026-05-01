"""
Shared UI components — SM-001
Owner: Robin Girardin

Reusable Streamlit components for mind maps, MCQs, and concept cards.
"""

# import streamlit as st
from studymind.core.schemas import MCQ, ConceptCard


def render_mermaid(mermaid_source: str) -> None:
    """
    Render a Mermaid diagram in Streamlit.

    Args:
        mermaid_source: Valid Mermaid diagram string.
    """
    # TODO(Robin): implement Mermaid rendering (streamlit-mermaid or markdown)
    raise NotImplementedError


def render_mcq(mcq: MCQ) -> str | None:
    """
    Render an MCQ and capture the user's choice.

    Args:
        mcq: The MCQ to display.

    Returns:
        The chosen answer label ("A", "B", "C", or "D"), or None if unanswered.
    """
    # TODO(Robin): implement MCQ radio buttons or buttons
    raise NotImplementedError


def render_concept_card(card: ConceptCard) -> None:
    """
    Render a concept summary card with description and code example.

    Args:
        card: The ConceptCard to display.
    """
    # TODO(Robin): implement concept card layout
    raise NotImplementedError
