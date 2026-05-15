"""
Manual smoke test for the AnalyzerAgent — SM-012

Exercises four representative branches against a real RAG store and a real
LLM provider (whatever LLM_PROVIDER points at in .env — Gemini, Claude, GPT,
Ollama, …). No mocking. Prints the AnalyzerOutput in a human-readable form.

Usage:
    # 1. configure .env (see top of CLAUDE.md for variable list)
    #    LLM_PROVIDER=google
    #    LLM_MODEL=gemini-2.0-flash
    #    GEMINI_API_KEY=...
    # 2. make sure data/vectordb/ is populated:
    #    python -m studymind.rag.ingestion
    # 3. run from project root:
    #    python -m scripts.smoke_analyzer
    #    # or filter to one case:
    #    python -m scripts.smoke_analyzer specific

The script is intentionally NOT a pytest test — it talks to live services
(LLM + vector store) and is meant for ad-hoc inspection during development.
Promote scenarios you care about to tests/integration/test_analyzer.py when
they stabilise.
"""

from __future__ import annotations

import argparse
import logging
import sys
import textwrap
from datetime import date

from studymind.agents.analyzer import AnalyzerAgent
from studymind.core.config import settings
from studymind.core.schemas import AnalyzerOutput, ProficiencyLevel, UserIntent
from studymind.core.session_state import SessionState, TopicPerformance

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


def _print_output(out: AnalyzerOutput) -> None:
    print(f"  intent           : {out.intent.value}")
    print(f"  topic            : {out.topic}")
    print(f"  is_in_scope      : {out.is_in_scope}")
    print(f"  is_weak_area     : {out.is_weak_area}")
    print(f"  source_chunks    : {len(out.source_chunks)}")
    for i, c in enumerate(out.source_chunks, start=1):
        score = f"{c.score:+.2f}" if c.score is not None else "n/a"
        print(f"    [{i}] score={score}  section={c.section!r}  source={c.source}")
    print()
    print("  --- summary ---")
    print(textwrap.indent(out.summary.strip(), "  "))
    print()


# ── Session factories ────────────────────────────────────────────────────────


def _session(level: ProficiencyLevel = ProficiencyLevel.BEGINNER) -> SessionState:
    """Fresh session for PyTorch with a generous deadline."""
    return SessionState(
        framework="PyTorch",
        target_level=level,
        deadline=date(2026, 12, 31),
    )


# ── Scenarios ────────────────────────────────────────────────────────────────


def scenario_specific(agent: AnalyzerAgent) -> None:
    """Specific in-scope query — exercises the happy path.

    Expect: is_in_scope=True, canonical topic like 'Autograd', non-empty
    chunks with positive cross-encoder scores, summary in beginner tone.
    """
    _print_subheader("specific :: 'explain autograd' (BEGINNER, GET_OVERVIEW)")
    out = agent.run(
        "explain autograd",
        _session(ProficiencyLevel.BEGINNER),
        intent=UserIntent.GET_OVERVIEW,
    )
    _print_output(out)


def scenario_broad(agent: AnalyzerAgent) -> None:
    """Broad query — exercises decompose → multi-retrieve → merge.

    Expect: is_in_scope=True, multiple retrieve() calls under the hood (one
    per sub-query), chunks drawn from several sections of the docs.
    """
    _print_subheader(
        "broad :: 'give me an overview of PyTorch' (INTERMEDIATE, GET_OVERVIEW)"
    )
    out = agent.run(
        "give me an overview of PyTorch",
        _session(ProficiencyLevel.INTERMEDIATE),
        intent=UserIntent.GET_OVERVIEW,
    )
    _print_output(out)


def scenario_out_of_scope(agent: AnalyzerAgent) -> None:
    """Off-topic query — exercises the out-of-scope short-circuit.

    Expect: is_in_scope=False, empty source_chunks, summary matches
    OUT_OF_SCOPE_TEMPLATE (no LLM call for summarisation).
    """
    _print_subheader(
        "out-of-scope :: 'how do Rust lifetimes work?' (BEGINNER, EXPLAIN_CONCEPT)"
    )
    out = agent.run(
        "how do Rust lifetimes work?",
        _session(ProficiencyLevel.BEGINNER),
        intent=UserIntent.EXPLAIN_CONCEPT,
    )
    _print_output(out)


def scenario_level_compare(agent: AnalyzerAgent) -> None:
    """Same query, two levels — exercises LEVEL_GUIDANCE differentiation.

    Expect: same topic, but BEGINNER summary uses analogies and avoids
    API names while ADVANCED summary cites class/method names directly.
    """
    query = "what is nn.Module?"
    _print_subheader(f"level-compare :: {query!r}  →  BEGINNER")
    out_b = agent.run(query, _session(ProficiencyLevel.BEGINNER), intent=UserIntent.EXPLAIN_CONCEPT)
    _print_output(out_b)

    _print_subheader(f"level-compare :: {query!r}  →  ADVANCED")
    out_a = agent.run(query, _session(ProficiencyLevel.ADVANCED), intent=UserIntent.EXPLAIN_CONCEPT)
    _print_output(out_a)


def scenario_followup(agent: AnalyzerAgent) -> None:
    """Follow-up resolution — pronoun query using conversation history.

    Expect: is_in_scope=True, the reformulation LLM call rewrites the query
    using the last 2 turns. Summary should address the follow-up context.
    """
    _print_subheader("followup :: 'explain it in more detail' (BEGINNER, GET_OVERVIEW)")
    session = _session(ProficiencyLevel.BEGINNER)
    session.conversation_history = [
        {"role": "user", "content": "what is autograd?"},
        {"role": "assistant", "content": "Autograd is PyTorch's automatic differentiation engine."},
    ]
    out = agent.run("explain it in more detail", session, intent=UserIntent.GET_OVERVIEW)
    _print_output(out)


def scenario_messy_canonicalization(agent: AnalyzerAgent) -> None:
    """Messy phrasing that requires token-match canonicalization.

    Expect: is_in_scope=True, topic canonicalizes from raw query
    'how does autograd actually work?' to catalog entry 'Autograd'.
    """
    _print_subheader("messy-canon :: 'how does autograd actually work?' (INTERMEDIATE, EXPLAIN_CONCEPT)")
    out = agent.run(
        "how does autograd actually work?",
        _session(ProficiencyLevel.INTERMEDIATE),
        intent=UserIntent.EXPLAIN_CONCEPT,
    )
    _print_output(out)


def scenario_informal_phrasing(agent: AnalyzerAgent) -> None:
    """Informal / colloquial query to test robustness.

    Expect: is_in_scope=True, despite casual phrasing ('wtf'),
    canonicalization finds the intent and retrieves relevant chunks.
    """
    _print_subheader("informal :: 'wtf is nn module for real?' (BEGINNER, GET_OVERVIEW)")
    out = agent.run(
        "wtf is nn module for real?",
        _session(ProficiencyLevel.BEGINNER),
        intent=UserIntent.GET_OVERVIEW,
    )
    _print_output(out)


def scenario_concept_card_structure(agent: AnalyzerAgent) -> None:
    """Concept card intent — structured 5-section output.

    Expect: is_in_scope=True, intent=EXPLAIN_CONCEPT, summary formatted
    as Definition / When to use / Key API / Code shape / Common pitfall.
    """
    _print_subheader("concept-card :: 'what is nn.Linear?' (INTERMEDIATE, EXPLAIN_CONCEPT)")
    out = agent.run(
        "what is nn.Linear?",
        _session(ProficiencyLevel.INTERMEDIATE),
        intent=UserIntent.EXPLAIN_CONCEPT,
    )
    _print_output(out)


def scenario_mindmap_structure(agent: AnalyzerAgent) -> None:
    """Mind map intent — hierarchical bullet outline.

    Expect: is_in_scope=True, intent=GENERATE_MINDMAP, summary formatted
    as outline (root → children → leaves) not a paragraph.
    """
    _print_subheader("mindmap :: 'what is nn.Module?' (BEGINNER, GENERATE_MINDMAP)")
    out = agent.run(
        "what is nn.Module?",
        _session(ProficiencyLevel.BEGINNER),
        intent=UserIntent.GENERATE_MINDMAP,
    )
    _print_output(out)


def scenario_broad_mindmap(agent: AnalyzerAgent) -> None:
    """Broad query with mind map intent — outline structure across topics.

    Expect: is_in_scope=True, broad query decomposes into sub-queries,
    summary is a hierarchical outline (not a paragraph) covering multiple topics.
    """
    _print_subheader("broad-mindmap :: 'give me an outline of PyTorch fundamentals' (INTERMEDIATE, GENERATE_MINDMAP)")
    out = agent.run(
        "give me an outline of PyTorch fundamentals",
        _session(ProficiencyLevel.INTERMEDIATE),
        intent=UserIntent.GENERATE_MINDMAP,
    )
    _print_output(out)


def scenario_weak_area_reinforcement(agent: AnalyzerAgent) -> None:
    """Weak-area reinforcement — topic user is struggling with.

    Expect: is_in_scope=True, is_weak_area=True, extra chunks pulled
    and summary emphasises foundational concepts (compare to non-weak query).
    """
    _print_subheader("weak-area :: 'explain autograd' (BEGINNER, GET_OVERVIEW) — marked as weak area")
    session = _session(ProficiencyLevel.BEGINNER)
    session.performance["Autograd"] = TopicPerformance(
        topic="Autograd",
        attempts=3,
        correct=1,
        last_attempted=date(2026, 5, 10),
    )
    out = agent.run("explain autograd", session, intent=UserIntent.GET_OVERVIEW)
    _print_output(out)


def scenario_short_query(agent: AnalyzerAgent) -> None:
    """Short single-word query — minimal context.

    Expect: is_in_scope=True, minimal preprocessing, direct retrieval.
    Verify canonicalization works on very sparse queries.
    """
    _print_subheader("short :: 'tensors' (BEGINNER, GET_OVERVIEW)")
    out = agent.run(
        "tensors",
        _session(ProficiencyLevel.BEGINNER),
        intent=UserIntent.GET_OVERVIEW,
    )
    _print_output(out)


SCENARIOS = {
    "specific": scenario_specific,
    "broad": scenario_broad,
    "out-of-scope": scenario_out_of_scope,
    "level-compare": scenario_level_compare,
    "followup": scenario_followup,
    "messy-canon": scenario_messy_canonicalization,
    "informal": scenario_informal_phrasing,
    "concept-card": scenario_concept_card_structure,
    "mindmap": scenario_mindmap_structure,
    "broad-mindmap": scenario_broad_mindmap,
    "weak-area": scenario_weak_area_reinforcement,
    "short": scenario_short_query,
}


# ── Entry point ──────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Manual smoke test for AnalyzerAgent.")
    parser.add_argument(
        "scenario",
        nargs="?",
        choices=list(SCENARIOS.keys()),
        default=None,
        help="Run only this scenario (default: run all four).",
    )
    args = parser.parse_args()

    _print_header(
        f"Analyzer smoke :: provider={settings.llm_provider}  model={settings.llm_model}"
    )
    print(f"  vector_store_path           : {settings.vector_store_path}")
    print(f"  out_of_scope_score_threshold: {settings.out_of_scope_score_threshold}")
    print(f"  analyzer_subquery_count     : {settings.analyzer_subquery_count}")
    print(f"  analyzer_reinforcement_chunks: {settings.analyzer_reinforcement_chunks}")

    agent = AnalyzerAgent()

    to_run = [SCENARIOS[args.scenario]] if args.scenario else list(SCENARIOS.values())
    for fn in to_run:
        try:
            fn(agent)
        except Exception as exc:  # noqa: BLE001 — surface any failure as a clear message
            print(f"\n!! scenario {fn.__name__} raised {type(exc).__name__}: {exc}\n")
            # Keep going so a single broken scenario does not hide the others.

    return 0


if __name__ == "__main__":
    sys.exit(main())
