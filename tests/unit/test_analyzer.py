"""
Unit tests for agents.analyzer — SM-012
Owner: Andrin Kohler

These tests exercise every branch of AnalyzerAgent.run() without making real
LLM or RAG calls. Two fixtures from conftest do most of the work:

* `mock_retrieve` patches `studymind.rag.retriever.retrieve`. Its default canned
  chunks have NO 'score' key, which the analyzer interprets as "no relevance
  signal — assume in-scope". Tests that need an out-of-scope branch override
  `mock_retrieve.return_value` with chunks that include explicit numeric scores.
* `sample_session` returns a `SessionState(framework='PyTorch', ...)`.

The local `_llm_call` symbol is patched directly via `mocker.patch` since the
shared `mock_llm_call` fixture targets `studymind.core.llm_client.llm_call`,
which does not exist (see Analyzer_Plan.md).
"""

from __future__ import annotations

from datetime import date

from studymind.agents.analyzer import AnalyzerAgent
from studymind.core.schemas import AnalyzerOutput, ProficiencyLevel, UserIntent
from studymind.core.session_state import SessionState, TopicPerformance

# ── Helpers ──────────────────────────────────────────────────────────────────

_LLM_CALL_PATH = "studymind.agents.analyzer._llm_call"
_RETRIEVE_PATH = "studymind.agents.analyzer.retrieve"
# `analyzer.py` does `from ...retriever import retrieve`, so the analyzer
# module holds its OWN reference to retrieve. Patching the source module
# (`studymind.rag.retriever.retrieve`) — as the conftest fixture does — does
# not affect the analyzer's binding. Tests patch the analyzer-local name
# directly to be safe.


def _chunk(text: str, section: str, score: float | None = None) -> dict:
    """Build a retrieve()-shaped chunk dict for tests."""
    base = {
        "text": text,
        "source": "nn.md",
        "url": "https://docs.pytorch.org/docs/2.11/nn.html",
        "section": section,
    }
    if score is not None:
        base["score"] = score
    return base


# ── Tests ────────────────────────────────────────────────────────────────────


def test_analyzer_run_specific_query(mocker, sample_session: SessionState):
    """In-scope query returns canonical topic, in_scope=True, populated chunks."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("nn.Module is the base class.", "torch.nn > Module", score=2.5),
            _chunk("Linear applies y = xA^T + b.", "torch.nn > Linear", score=2.1),
        ],
    )
    mocker.patch(_LLM_CALL_PATH, return_value="A concise summary.")

    agent = AnalyzerAgent()
    out = agent.run("how does nn.Module work?", sample_session)

    assert isinstance(out, AnalyzerOutput)
    assert out.is_in_scope is True
    assert out.is_weak_area is False
    assert out.intent == UserIntent.GET_OVERVIEW
    # Stage-1 canonicalisation: "torch.nn > Module" contains tokens of "nn.Module".
    assert out.topic == "nn.Module"
    assert len(out.source_chunks) == 2
    assert out.source_chunks[0].score == 2.5
    assert out.summary == "A concise summary."


def test_analyzer_run_out_of_scope(mocker, sample_session: SessionState):
    """Off-topic query (max score below threshold) short-circuits with template message."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("Some text.", "torch.nn", score=-5.0),
            _chunk("More text.", "torch.optim", score=-6.0),
        ],
    )
    llm_mock = mocker.patch(_LLM_CALL_PATH, return_value="should not be called")

    agent = AnalyzerAgent()
    out = agent.run("tell me about Rust borrow checker", sample_session)

    assert out.is_in_scope is False
    assert out.source_chunks == []
    assert "Rust borrow checker" in out.summary
    assert "PyTorch" in out.summary
    # No LLM call should happen on the out-of-scope path.
    llm_mock.assert_not_called()


def test_analyzer_run_treats_missing_scores_as_in_scope(
    mocker, sample_session: SessionState, mock_retrieve
):
    """`score is None` is treated as 'no signal' → in-scope (matches conftest fixture)."""
    mocker.patch(_RETRIEVE_PATH, side_effect=mock_retrieve)
    mocker.patch(_LLM_CALL_PATH, return_value="Summary.")

    agent = AnalyzerAgent()
    out = agent.run("explain nn.Module", sample_session)

    assert out.is_in_scope is True
    assert out.summary == "Summary."


def test_analyzer_run_broad_query_decomposes(mocker, sample_session: SessionState):
    """Broad query triggers decomposition + multiple sub-retrievals."""
    retrieve_mock = mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("Tensor basics.", "torch > Tensors", score=2.0),
            _chunk("Autograd intro.", "torch.autograd", score=1.8),
        ],
    )
    # First LLM call = decompose; subsequent calls = summarise.
    llm_mock = mocker.patch(
        _LLM_CALL_PATH,
        side_effect=[
            "Tensors\nAutograd\nnn.Module\nTraining Loop",  # decompose output
            "A broad summary covering everything.",  # summarise output
        ],
    )

    agent = AnalyzerAgent()
    out = agent.run("explain everything about PyTorch", sample_session)

    # LLM called at least for decompose + summarise (+ possibly canonicalize).
    assert llm_mock.call_count >= 2
    # retrieve() called once per sub-query (4 by default).
    assert retrieve_mock.call_count == 4
    assert out.is_in_scope is True
    assert out.summary == "A broad summary covering everything."
    # Broad queries skip canonicalisation — topic must be the framework name,
    # NOT the section of whichever chunk happened to land first.
    assert out.topic == sample_session.framework
    assert out.topic != "torch > Tensors"
    assert out.topic != "torch.autograd"


def test_analyzer_run_followup_triggers_reformulation(
    mocker, sample_session: SessionState
):
    """Pronoun query with no domain anchor goes through the reformulation LLM."""
    sample_session.conversation_history = [
        {"role": "user", "content": "explain autograd"},
        {"role": "assistant", "content": "Autograd is PyTorch's autodiff engine."},
    ]
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("Autograd internals.", "torch.autograd > Function", score=2.5),
        ],
    )
    llm_mock = mocker.patch(
        _LLM_CALL_PATH,
        side_effect=[
            "How does autograd compute gradients in detail?",  # reformulation
            "Detailed summary.",  # summarisation
        ],
    )

    agent = AnalyzerAgent()
    out = agent.run("explain it more deeply", sample_session)

    # Reformulation LLM call should be the first one.
    assert llm_mock.call_count >= 2
    first_call_args = llm_mock.call_args_list[0]
    # The reformulation prompt should contain the conversation history.
    rendered_prompt = first_call_args[0][0]
    assert "autograd" in rendered_prompt.lower()
    assert out.is_in_scope is True


def test_analyzer_run_weak_area_reinforcement(mocker, sample_session: SessionState):
    """Topic in weak_areas triggers extra retrieval + is_weak_area flag."""
    # Make "Autograd" a weak area: 1/3 correct → 33% → is_weak True.
    sample_session.performance["Autograd"] = TopicPerformance(
        topic="Autograd", attempts=3, correct=1, last_attempted=date(2025, 7, 1)
    )

    retrieve_mock = mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("Autograd basics.", "torch.autograd", score=2.0),
        ],
    )
    mocker.patch(_LLM_CALL_PATH, return_value="Reinforced summary.")

    agent = AnalyzerAgent()
    out = agent.run("autograd", sample_session)

    # retrieve() called twice: main query + reinforcement query.
    assert retrieve_mock.call_count == 2
    assert out.is_weak_area is True


def test_analyzer_canonicalises_raw_query(mocker, sample_session: SessionState):
    """A messy user query collapses to a canonical catalog entry."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("Autograd description.", "torch.autograd", score=2.0),
        ],
    )
    mocker.patch(_LLM_CALL_PATH, return_value="Summary.")

    agent = AnalyzerAgent()
    out = agent.run("how does autograd actually work under the hood?", sample_session)

    # Stage 1: "torch.autograd" contains tokens of "Autograd" → matches.
    assert out.topic == "Autograd"


def test_analyzer_intent_changes_summarisation_template(
    mocker, sample_session: SessionState
):
    """Different intents produce different user prompts (template selection)."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[
            _chunk("nn.Module is base class.", "torch.nn > Module", score=2.0),
        ],
    )
    llm_mock = mocker.patch(_LLM_CALL_PATH, return_value="Summary.")

    agent = AnalyzerAgent()
    agent.run("explain nn.Module", sample_session, intent=UserIntent.GET_OVERVIEW)
    overview_prompt = llm_mock.call_args_list[-1][0][0]

    llm_mock.reset_mock()
    agent.run("explain nn.Module", sample_session, intent=UserIntent.EXPLAIN_CONCEPT)
    concept_prompt = llm_mock.call_args_list[-1][0][0]

    # The two prompts must differ since they pull from different templates.
    assert overview_prompt != concept_prompt
    # Concept card template enforces the five fixed Markdown sections.
    assert "### Definition" in concept_prompt
    assert "### Code shape" in concept_prompt
    # The overview template does not request the concept-card structure.
    assert "### Definition" not in overview_prompt


def test_analyzer_level_guidance_changes_system_prompt(
    mocker, sample_session: SessionState
):
    """Different target_levels produce different system prompts."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[_chunk("X.", "torch.nn > Module", score=2.0)],
    )
    llm_mock = mocker.patch(_LLM_CALL_PATH, return_value="Summary.")

    sample_session.target_level = ProficiencyLevel.BEGINNER
    agent = AnalyzerAgent()
    agent.run("explain nn.Module", sample_session)
    beginner_system = llm_mock.call_args_list[-1].kwargs["system"]

    sample_session.target_level = ProficiencyLevel.ADVANCED
    llm_mock.reset_mock()
    agent.run("explain nn.Module", sample_session)
    advanced_system = llm_mock.call_args_list[-1].kwargs["system"]

    assert beginner_system != advanced_system
    assert "analogy" in beginner_system.lower()
    assert "precise" in advanced_system.lower()


def test_analyzer_out_of_scope_response_uses_template_text(
    mocker, sample_session: SessionState
):
    """OUT_OF_SCOPE_TEMPLATE is used verbatim (no LLM polishing)."""
    mocker.patch(
        _RETRIEVE_PATH,
        return_value=[_chunk("Irrelevant.", "torch.nn", score=-4.0)],
    )
    mocker.patch(_LLM_CALL_PATH, return_value="should not be called")

    agent = AnalyzerAgent()
    out = agent.run("how do JavaScript promises work?", sample_session)

    assert out.is_in_scope is False
    assert "I couldn't find documentation" in out.summary
    assert "JavaScript promises" in out.summary
