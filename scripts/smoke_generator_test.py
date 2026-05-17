"""
Manual smoke test for the GeneratorAgent — SM-020, SM-021, SM-022

Exercises all three artefact types (mindmap, concept card, MCQs) against a real
RAG store and a real LLM provider (whatever LLM_PROVIDER points at in .env —
Gemini, Claude, GPT, Ollama, …). No mocking. Prints each artefact in a
human-readable form.

Usage:
    # 1. configure .env (see top of CLAUDE.md for variable list)
    #    LLM_PROVIDER=anthropic
    #    LLM_MODEL=claude-sonnet-4-20250514
    #    ANTHROPIC_API_KEY=...
    # 2. make sure data/vectordb/ is populated:
    #    python -m studymind.rag.ingestion
    # 3. run from project root:
    #    python -m scripts.smoke_generator_test
    #    # or filter to one scenario:
    #    python -m scripts.smoke_generator_test mindmap

The script is intentionally NOT a pytest test — it talks to live services
(LLM + vector store) and is meant for ad-hoc inspection during development.
Promote scenarios you care about to tests/integration/ when they stabilise.
"""

from __future__ import annotations

import argparse
import logging
import sys
import textwrap
from datetime import date

from studymind.agents.analyzer import AnalyzerAgent
from studymind.agents.generator import GeneratorAgent
from studymind.core.config import settings
from studymind.core.schemas import (
    MCQ,
    ConceptCard,
    MindMapOutput,
    ProficiencyLevel,
    UserIntent,
)
from studymind.core.session_state import SessionState

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


# ── Pretty printing ───────────────────────────────────────────────────────────


def _hr(char: str = "─", width: int = 80) -> str:
    return char * width


def _print_header(title: str) -> None:
    print()
    print(_hr("═"))
    print(f"  {title}")
    print(_hr("═"))


def _print_subheader(title: str) -> None:
    print()
    print(_hr("─"))
    print(f"  {title}")
    print(_hr("─"))


def _print_mindmap(mm: MindMapOutput) -> None:
    print(f"  topic         : {mm.topic}")
    print(f"  diagram lines : {len(mm.mermaid_source.splitlines())}")
    print()
    # Print first 8 lines of the diagram so the output stays readable.
    lines = mm.mermaid_source.splitlines()
    for line in lines[:8]:
        print("  " + line)
    if len(lines) > 8:
        print(f"  … ({len(lines) - 8} more lines)")
    print()


def _print_concept_card(card: ConceptCard) -> None:
    print(f"  concept       : {card.concept}")
    print()
    print("  ## Definition")
    print(textwrap.indent(card.definition.strip(), "  "))
    print()
    print("  ## When to Use")
    print(textwrap.indent(card.when_to_use.strip(), "  "))
    print()
    print("  ## Key API")
    print(textwrap.indent(card.key_api.strip(), "  "))
    print()
    print("  ## Code")
    for line in card.code_example.strip().splitlines():
        print("  " + line)
    print()
    print("  ## Pitfall")
    print(textwrap.indent(card.pitfall.strip(), "  "))
    print()


def _print_mcqs(mcqs: list[MCQ]) -> None:
    for i, mcq in enumerate(mcqs, 1):
        print(f"  Q{i}: {mcq.question}")
        for label, text in mcq.choices.items():
            marker = "★" if label == mcq.correct_answer else " "
            print(f"    {marker} {label}) {text}")
        print(f"    → {mcq.explanation}")
        print()


# ── Session factory ───────────────────────────────────────────────────────────


def _session(level: ProficiencyLevel = ProficiencyLevel.BEGINNER) -> SessionState:
    """Fresh PyTorch session with a generous deadline."""
    return SessionState(
        framework="PyTorch",
        target_level=level,
        deadline=date(2026, 12, 31),
    )


# ── Scenarios ────────────────────────────────────────────────────────────────


def scenario_mindmap(analyzer: AnalyzerAgent, generator: GeneratorAgent) -> None:
    """Generate a Mermaid mindmap for the nn.Module hierarchy.

    Expect: valid MindMapOutput, nodes annotated with [why:] or [how:].
    """
    _print_subheader("mindmap :: 'explain the nn.Module hierarchy' (BEGINNER)")
    session = _session(ProficiencyLevel.BEGINNER)
    analysed = analyzer.run(
        "explain the nn.Module hierarchy",
        session,
        intent=UserIntent.GENERATE_MINDMAP,
    )
    print(f"  analyzer topic   : {analysed.topic}")
    print(f"  analyzer in_scope: {analysed.is_in_scope}")
    if not analysed.is_in_scope:
        print("  [out of scope — skipping generator call]")
        return
    mm = generator.generate_mindmap(analysed, level=session.target_level)
    _print_mindmap(mm)


def scenario_concept_card(analyzer: AnalyzerAgent, generator: GeneratorAgent) -> None:
    """Generate a five-section concept card for autograd.

    Expect: ConceptCard with all 5 fields populated; code_example has no fence.
    """
    _print_subheader("concept card :: 'explain autograd' (BEGINNER)")
    session = _session(ProficiencyLevel.BEGINNER)
    analysed = analyzer.run(
        "explain autograd",
        session,
        intent=UserIntent.EXPLAIN_CONCEPT,
    )
    print(f"  analyzer topic   : {analysed.topic}")
    print(f"  analyzer in_scope: {analysed.is_in_scope}")
    if not analysed.is_in_scope:
        print("  [out of scope — skipping generator call]")
        return
    card = generator.generate_concept_card(analysed.topic, analysed)
    _print_concept_card(card)


def scenario_mcqs(analyzer: AnalyzerAgent, generator: GeneratorAgent) -> None:
    """Generate 5 MCQs about autograd at BEGINNER level.

    Expect: list of 5 MCQ objects, each with A/B/C/D choices.
    """
    _print_subheader("MCQs :: 'quiz me on autograd' (BEGINNER)")
    session = _session(ProficiencyLevel.BEGINNER)
    analysed = analyzer.run(
        "quiz me on autograd",
        session,
        intent=UserIntent.GET_OVERVIEW,
    )
    print(f"  analyzer topic   : {analysed.topic}")
    print(f"  analyzer in_scope: {analysed.is_in_scope}")
    if not analysed.is_in_scope:
        print("  [out of scope — skipping generator call]")
        return
    mcqs = generator.generate_mcqs(analysed, session, n=5)
    print(f"  questions returned: {len(mcqs)}")
    print()
    _print_mcqs(mcqs)


def scenario_intermediate_mindmap(analyzer: AnalyzerAgent, generator: GeneratorAgent) -> None:
    """Mindmap at INTERMEDIATE level — different calibration than BEGINNER.

    Expect: topic, deeper/more technical node content.
    """
    _print_subheader("mindmap (intermediate) :: 'optimizer algorithms' (INTERMEDIATE)")
    session = _session(ProficiencyLevel.INTERMEDIATE)
    analysed = analyzer.run(
        "mindmap for optimizer algorithms",
        session,
        intent=UserIntent.GENERATE_MINDMAP,
    )
    if not analysed.is_in_scope:
        print("  [out of scope — skipping generator call]")
        return
    mm = generator.generate_mindmap(analysed, level=session.target_level)
    _print_mindmap(mm)


SCENARIOS = {
    "mindmap": scenario_mindmap,
    "concept": scenario_concept_card,
    "mcqs": scenario_mcqs,
    "inter-mm": scenario_intermediate_mindmap,
}


# ── Entry point ──────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Manual smoke test for GeneratorAgent.")
    parser.add_argument(
        "scenario",
        nargs="?",
        choices=list(SCENARIOS.keys()),
        default=None,
        help="Run only this scenario (default: run all).",
    )
    args = parser.parse_args()

    _print_header(
        f"Generator smoke :: provider={settings.llm_provider}  model={settings.llm_model}"
    )
    print(f"  vector_store_path: {settings.vector_store_path}")

    analyzer = AnalyzerAgent()
    generator = GeneratorAgent()

    to_run = [SCENARIOS[args.scenario]] if args.scenario else list(SCENARIOS.values())
    for fn in to_run:
        try:
            fn(analyzer, generator)
        except Exception as exc:  # noqa: BLE001 — surface any failure clearly
            print(f"\n!! scenario {fn.__name__} raised {type(exc).__name__}: {exc}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
