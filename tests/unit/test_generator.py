"""
Unit tests for agents.generator — SM-020, SM-021, SM-022
Owner: Semrawit Haile
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from studymind.agents.generator import (
    GeneratorAgent,
    _extract_mermaid,
    _parse_concept_card,
    _parse_mcqs,
    _validate_mermaid,
)
from studymind.core.exceptions import AgentError
from studymind.core.schemas import MCQ, AnalyzerOutput, ConceptCard, MindMapOutput

# ── Shared test data ──────────────────────────────────────────────────────────

PYTORCH_SUMMARY = """\
PyTorch is an open-source deep learning framework built around the nn.Module
base class. Every layer (nn.Linear, nn.Conv2d, nn.ReLU) subclasses nn.Module
and implements forward(). Modules are composed with nn.Sequential. The Tensor
class stores multi-dimensional data and tracks gradients via autograd.
Optimizers (SGD, Adam) update parameters by consuming the computed gradients.
"""

TRANSFORMER_SUMMARY = """\
The Transformer architecture replaces recurrence with self-attention.
The encoder maps an input sequence to contextual embeddings; the decoder
generates the output token-by-token. Multi-head attention computes queries,
keys, and values in parallel across h heads, allowing each token to attend
to all others. Positional encodings inject sequence order into the embeddings.
Layer normalisation and residual connections stabilise training.
"""

# Minimal valid Mermaid mindmap strings returned by a mocked LLM.

PYTORCH_MERMAID = """\
mindmap
  root((PyTorch))
    nn.Module[why: base class every layer inherits from]
      nn.Linear[how: applies a learnable linear transformation]
      nn.Conv2d[how: extracts spatial features via sliding filters]
      nn.Sequential[how: chains modules into a single forward pass]
    Tensor[why: core data structure for all computations]
      autograd[how: tracks operations for automatic differentiation]
    Optimizer[why: updates model weights to minimise loss]
      SGD[how: moves weights opposite to the gradient]
      Adam[how: adapts per-parameter learning rates]
"""

TRANSFORMER_MERMAID = """\
mindmap
  root((Transformer))
    Encoder[why: converts input tokens into contextual embeddings]
      MultiHeadAttention[how: attends to all positions simultaneously]
      PositionalEncoding[how: injects token order into embeddings]
    Decoder[why: generates output sequence token by token]
      MaskedAttention[how: prevents attending to future tokens]
      CrossAttention[how: queries encoder output at each step]
    LayerNorm[why: stabilises activations across training]
    ResidualConnection[why: prevents vanishing gradients in deep stacks]
"""

# Valid concept-card response produced by the mocked LLM.
AUTOGRAD_CONCEPT_CARD_RAW = """\
## Definition
Autograd is PyTorch's automatic differentiation engine. It records operations
on tensors and computes gradients via reverse-mode differentiation.

## When to Use
Use autograd whenever you train a neural network and need gradients to update
parameters without computing derivatives by hand.

## Key API
- `tensor.backward()` — triggers gradient computation from a scalar output
- `tensor.grad` — stores the accumulated gradient after `backward()`
- `torch.no_grad()` — context manager that disables gradient tracking

## Code
```python
import torch
x = torch.tensor(2.0, requires_grad=True)
y = x ** 2
y.backward()
print(x.grad)  # tensor(4.)
```

## Pitfall
Forgetting to call `optimizer.zero_grad()` before `backward()` causes gradients
to accumulate across steps, corrupting parameter updates.
"""

# Valid MCQ JSON returned by the mocked LLM.
_MCQ_JSON = json.dumps(
    [
        {
            "question": "What does nn.Module.forward() define?",
            "choices": {
                "A": "The loss function",
                "B": "The computation performed at every call",
                "C": "The optimizer step",
                "D": "The data loading logic",
            },
            "correct_answer": "B",
            "explanation": "forward() defines the model's computation graph.",
        },
        {
            "question": "Which class is the base for all PyTorch layers?",
            "choices": {
                "A": "torch.Tensor",
                "B": "torch.optim.Optimizer",
                "C": "nn.Module",
                "D": "nn.Sequential",
            },
            "correct_answer": "C",
            "explanation": "nn.Module is the abstract base class every layer subclasses.",
        },
        {
            "question": "What does autograd track?",
            "choices": {
                "A": "Dataset splits",
                "B": "Model hyperparameters",
                "C": "Operations on tensors for gradient computation",
                "D": "GPU memory allocation",
            },
            "correct_answer": "C",
            "explanation": "autograd records operations and computes gradients via backprop.",
        },
        {
            "question": "Which optimizer adapts per-parameter learning rates?",
            "choices": {
                "A": "SGD",
                "B": "Adam",
                "C": "RMSProp",
                "D": "Adagrad",
            },
            "correct_answer": "B",
            "explanation": "Adam uses first and second moment estimates for adaptive rates.",
        },
        {
            "question": "What does nn.Sequential do?",
            "choices": {
                "A": "Shuffles training data",
                "B": "Chains modules into a single forward pass",
                "C": "Computes the gradient",
                "D": "Saves model weights",
            },
            "correct_answer": "B",
            "explanation": "nn.Sequential applies modules in the order they are given.",
        },
    ]
)


# LLM response wrapped in a fence, as the real API would return it.
def _fenced(source: str) -> str:
    return f"```mermaid\n{source}\n```"


@pytest.fixture
def agent() -> GeneratorAgent:
    return GeneratorAgent()


@pytest.fixture
def pytorch_input() -> AnalyzerOutput:
    return AnalyzerOutput(
        topic="PyTorch nn.Module hierarchy",
        summary=PYTORCH_SUMMARY,
        source_chunks=[],  # empty — schema requires list[SourceChunk], not list[str]
    )


@pytest.fixture
def transformer_input() -> AnalyzerOutput:
    return AnalyzerOutput(
        topic="Transformer attention",
        summary=TRANSFORMER_SUMMARY,
        source_chunks=[],
    )


@pytest.fixture
def autograd_input() -> AnalyzerOutput:
    return AnalyzerOutput(
        topic="autograd",
        summary=PYTORCH_SUMMARY,
        source_chunks=[],
    )


# ── _extract_mermaid ──────────────────────────────────────────────────────────


class TestExtractMermaid:
    def test_extracts_valid_fence(self):
        raw = f"Here you go:\n{_fenced(PYTORCH_MERMAID)}\nDone."
        result = _extract_mermaid(raw)
        assert result is not None
        assert result.startswith("mindmap")

    def test_returns_none_when_no_fence(self):
        assert _extract_mermaid("Just some text, no mermaid here.") is None

    def test_returns_none_for_non_mindmap_fence(self):
        raw = "```mermaid\ngraph TD\n  A --> B\n```"
        assert _extract_mermaid(raw) is None

    def test_case_insensitive_fence(self):
        raw = f"```Mermaid\n{PYTORCH_MERMAID}\n```"
        result = _extract_mermaid(raw)
        assert result is not None


# ── _validate_mermaid ─────────────────────────────────────────────────────────


class TestValidateMermaid:
    def test_valid_pytorch_source(self):
        assert _validate_mermaid(PYTORCH_MERMAID) is True

    def test_valid_transformer_source(self):
        assert _validate_mermaid(TRANSFORMER_MERMAID) is True

    def test_missing_mindmap_keyword(self):
        bad = PYTORCH_MERMAID.replace("mindmap", "graph TD")
        assert _validate_mermaid(bad) is False

    def test_missing_root_node(self):
        bad = "mindmap\n  SomeNode[why: orphan]"
        assert _validate_mermaid(bad) is False

    def test_too_few_lines(self):
        assert _validate_mermaid("mindmap\n  root((X))") is False

    def test_embedded_fence_rejected(self):
        bad = PYTORCH_MERMAID + "\n```"
        assert _validate_mermaid(bad) is False


# ── generate_mindmap — happy paths ────────────────────────────────────────────


class TestGenerateMindmapHappyPath:
    """Query 1: PyTorch nn.Module hierarchy."""

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_pytorch_returns_mindmap_output(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)

        assert isinstance(result, MindMapOutput)
        assert result.topic == "PyTorch nn.Module hierarchy"
        assert result.mermaid_source.startswith("mindmap")

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_pytorch_contains_root_node(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)
        assert "root((PyTorch))" in result.mermaid_source

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_pytorch_nodes_have_why_or_how_labels(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)
        node_lines = [
            line
            for line in result.mermaid_source.splitlines()
            if "[" in line and "root" not in line
        ]
        assert len(node_lines) >= 3
        for line in node_lines:
            assert (
                "[why:" in line or "[how:" in line
            ), f"Node line missing 'why/how' annotation: {line!r}"

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_pytorch_llm_called_with_correct_system(self, mock_llm, agent, pytorch_input):
        agent.generate_mindmap(pytorch_input)
        _, kwargs = mock_llm.call_args
        assert "mindmap" in kwargs["system"].lower()
        assert "why" in kwargs["system"].lower()
        assert "how" in kwargs["system"].lower()

    """Query 2: Transformer attention."""

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(TRANSFORMER_MERMAID))
    def test_transformer_returns_mindmap_output(self, mock_llm, agent, transformer_input):
        result = agent.generate_mindmap(transformer_input)

        assert isinstance(result, MindMapOutput)
        assert result.topic == "Transformer attention"
        assert "root((Transformer))" in result.mermaid_source

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(TRANSFORMER_MERMAID))
    def test_transformer_encoder_decoder_present(self, mock_llm, agent, transformer_input):
        result = agent.generate_mindmap(transformer_input)
        assert "Encoder" in result.mermaid_source
        assert "Decoder" in result.mermaid_source

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(TRANSFORMER_MERMAID))
    def test_transformer_nodes_have_why_or_how_labels(self, mock_llm, agent, transformer_input):
        result = agent.generate_mindmap(transformer_input)
        node_lines = [
            line
            for line in result.mermaid_source.splitlines()
            if "[" in line and "root" not in line
        ]
        assert len(node_lines) >= 3
        for line in node_lines:
            assert (
                "[why:" in line or "[how:" in line
            ), f"Node line missing 'why/how' annotation: {line!r}"


# ── generate_mindmap — retry logic ────────────────────────────────────────────


class TestGenerateMindmapRetry:
    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "Sorry, here is a mindmap:\n\nSome prose without a fence.",  # bad first
            _fenced(PYTORCH_MERMAID),  # good retry
        ],
    )
    def test_retries_once_on_malformed_response(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)

        assert isinstance(result, MindMapOutput)
        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "No fence here.",  # bad first
            _fenced(PYTORCH_MERMAID),  # good retry
        ],
    )
    def test_retry_prompt_contains_correction_suffix(self, mock_llm, agent, pytorch_input):
        agent.generate_mindmap(pytorch_input)

        first_prompt = mock_llm.call_args_list[0][0][0]
        retry_prompt = mock_llm.call_args_list[1][0][0]
        assert len(retry_prompt) > len(first_prompt)
        assert "valid Mermaid mindmap block" in retry_prompt

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "No fence.",  # bad first
            "Still no fence.",  # bad retry
        ],
    )
    def test_raises_agent_error_after_failed_retry(self, mock_llm, agent, pytorch_input):
        with pytest.raises(AgentError, match="failed to produce a valid Mermaid mindmap"):
            agent.generate_mindmap(pytorch_input)

        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["No fence.", "Still no fence."],
    )
    def test_error_message_includes_topic(self, mock_llm, agent, pytorch_input):
        with pytest.raises(AgentError) as exc_info:
            agent.generate_mindmap(pytorch_input)
        assert "PyTorch nn.Module hierarchy" in str(exc_info.value)

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["No fence.", "Still no fence."],
    )
    def test_llm_called_exactly_twice_on_double_failure(self, mock_llm, agent, pytorch_input):
        with pytest.raises(AgentError):
            agent.generate_mindmap(pytorch_input)
        assert mock_llm.call_count == 2


# ── generate_mindmap — level parameter ───────────────────────────────────────


class TestGenerateMindmapLevel:
    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_level_is_forwarded_to_prompt(self, mock_llm, agent, pytorch_input):
        agent.generate_mindmap(pytorch_input, level="advanced")
        first_prompt = mock_llm.call_args_list[0][0][0]
        assert "advanced" in first_prompt

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_default_level_is_beginner(self, mock_llm, agent, pytorch_input):
        agent.generate_mindmap(pytorch_input)
        first_prompt = mock_llm.call_args_list[0][0][0]
        assert "beginner" in first_prompt


# ── MindMapOutput contract ────────────────────────────────────────────────────


class TestMindMapOutputContract:
    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_output_is_string(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)
        assert isinstance(result.mermaid_source, str)

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_output_has_no_fence_wrapper(self, mock_llm, agent, pytorch_input):
        """mermaid_source must be the raw diagram, not wrapped in backticks."""
        result = agent.generate_mindmap(pytorch_input)
        assert "```" not in result.mermaid_source

    @patch("studymind.agents.generator._llm_call", return_value=_fenced(PYTORCH_MERMAID))
    def test_output_topic_matches_input(self, mock_llm, agent, pytorch_input):
        result = agent.generate_mindmap(pytorch_input)
        assert result.topic == pytorch_input.topic


# ── _parse_concept_card ───────────────────────────────────────────────────────


class TestParseConceptCard:
    def test_parses_all_five_sections(self):
        card = _parse_concept_card(AUTOGRAD_CONCEPT_CARD_RAW, "autograd")
        assert card is not None
        assert isinstance(card, ConceptCard)

    def test_field_values_are_correct(self):
        card = _parse_concept_card(AUTOGRAD_CONCEPT_CARD_RAW, "autograd")
        assert card is not None
        assert "automatic differentiation" in card.definition
        assert "train" in card.when_to_use.lower()
        assert "backward" in card.key_api
        assert "zero_grad" in card.pitfall

    def test_code_fence_is_stripped(self):
        card = _parse_concept_card(AUTOGRAD_CONCEPT_CARD_RAW, "autograd")
        assert card is not None
        # code_example must be the raw snippet, not wrapped in backticks
        assert "```" not in card.code_example
        assert "import torch" in card.code_example

    def test_concept_field_matches_input(self):
        card = _parse_concept_card(AUTOGRAD_CONCEPT_CARD_RAW, "autograd")
        assert card is not None
        assert card.concept == "autograd"

    def test_returns_none_when_section_missing(self):
        bad = AUTOGRAD_CONCEPT_CARD_RAW.replace("## Pitfall\n", "")
        assert _parse_concept_card(bad, "autograd") is None

    def test_sections_have_distinct_content(self):
        card = _parse_concept_card(AUTOGRAD_CONCEPT_CARD_RAW, "autograd")
        assert card is not None
        # Four distinct string values (they should not all be the same)
        assert len({card.definition, card.when_to_use, card.key_api, card.pitfall}) == 4


# ── generate_concept_card — happy path ───────────────────────────────────────


class TestGenerateConceptCardHappyPath:
    @patch(
        "studymind.agents.generator._llm_call",
        return_value=AUTOGRAD_CONCEPT_CARD_RAW,
    )
    def test_returns_concept_card(self, mock_llm, agent, autograd_input):
        card = agent.generate_concept_card("autograd", autograd_input)
        assert isinstance(card, ConceptCard)
        assert card.concept == "autograd"

    @patch(
        "studymind.agents.generator._llm_call",
        return_value=AUTOGRAD_CONCEPT_CARD_RAW,
    )
    def test_all_fields_populated(self, mock_llm, agent, autograd_input):
        card = agent.generate_concept_card("autograd", autograd_input)
        assert card.definition
        assert card.when_to_use
        assert card.key_api
        assert card.code_example
        assert card.pitfall

    @patch(
        "studymind.agents.generator._llm_call",
        return_value=AUTOGRAD_CONCEPT_CARD_RAW,
    )
    def test_concept_card_system_prompt_used(self, mock_llm, agent, autograd_input):
        agent.generate_concept_card("autograd", autograd_input)
        _, kwargs = mock_llm.call_args
        assert "five labeled sections" in kwargs["system"]

    @patch(
        "studymind.agents.generator._llm_call",
        return_value=AUTOGRAD_CONCEPT_CARD_RAW,
    )
    def test_concept_name_in_user_prompt(self, mock_llm, agent, autograd_input):
        agent.generate_concept_card("autograd", autograd_input)
        prompt = mock_llm.call_args_list[0][0][0]
        assert "autograd" in prompt


# ── generate_concept_card — retry logic ──────────────────────────────────────


class TestGenerateConceptCardRetry:
    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "Some prose with no sections.",  # bad first
            AUTOGRAD_CONCEPT_CARD_RAW,  # good retry
        ],
    )
    def test_retries_once_on_malformed_response(self, mock_llm, agent, autograd_input):
        card = agent.generate_concept_card("autograd", autograd_input)
        assert isinstance(card, ConceptCard)
        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "Bad response.",
            AUTOGRAD_CONCEPT_CARD_RAW,
        ],
    )
    def test_retry_prompt_contains_correction_suffix(self, mock_llm, agent, autograd_input):
        agent.generate_concept_card("autograd", autograd_input)
        first_prompt = mock_llm.call_args_list[0][0][0]
        retry_prompt = mock_llm.call_args_list[1][0][0]
        assert len(retry_prompt) > len(first_prompt)
        assert "five sections" in retry_prompt

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["No sections.", "Still no sections."],
    )
    def test_raises_agent_error_after_double_failure(self, mock_llm, agent, autograd_input):
        with pytest.raises(AgentError, match="failed to produce a valid concept card"):
            agent.generate_concept_card("autograd", autograd_input)
        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["No sections.", "Still no sections."],
    )
    def test_error_message_includes_concept(self, mock_llm, agent, autograd_input):
        with pytest.raises(AgentError) as exc_info:
            agent.generate_concept_card("autograd", autograd_input)
        assert "autograd" in str(exc_info.value)


# ── _parse_mcqs ───────────────────────────────────────────────────────────────


class TestParseMcqs:
    def test_parses_valid_json_array(self):
        result = _parse_mcqs(_MCQ_JSON)
        assert result is not None
        assert len(result) == 5
        assert all(isinstance(q, MCQ) for q in result)

    def test_returns_none_for_invalid_json(self):
        assert _parse_mcqs("not json at all") is None

    def test_returns_none_for_empty_array(self):
        assert _parse_mcqs("[]") is None

    def test_strips_json_markdown_fence(self):
        fenced = f"```json\n{_MCQ_JSON}\n```"
        result = _parse_mcqs(fenced)
        assert result is not None
        assert len(result) == 5

    def test_returns_none_for_invalid_correct_answer(self):
        items = json.loads(_MCQ_JSON)
        items[0]["correct_answer"] = "E"  # invalid
        assert _parse_mcqs(json.dumps(items)) is None

    def test_returns_none_for_missing_choices_key(self):
        items = json.loads(_MCQ_JSON)
        items[0]["choices"] = {"A": "x", "B": "y"}  # missing C, D
        assert _parse_mcqs(json.dumps(items)) is None

    def test_choices_and_answer_preserved(self):
        result = _parse_mcqs(_MCQ_JSON)
        assert result is not None
        first = result[0]
        assert set(first.choices) == {"A", "B", "C", "D"}
        assert first.correct_answer in {"A", "B", "C", "D"}


# ── generate_mcqs — happy path ────────────────────────────────────────────────


class TestGenerateMcqsHappyPath:
    @patch("studymind.agents.generator._llm_call", return_value=_MCQ_JSON)
    def test_returns_list_of_mcqs(self, mock_llm, agent, pytorch_input, sample_session):
        mcqs = agent.generate_mcqs(pytorch_input, sample_session)
        assert isinstance(mcqs, list)
        assert len(mcqs) == 5
        assert all(isinstance(q, MCQ) for q in mcqs)

    @patch("studymind.agents.generator._llm_call", return_value=_MCQ_JSON)
    def test_each_mcq_has_required_fields(self, mock_llm, agent, pytorch_input, sample_session):
        mcqs = agent.generate_mcqs(pytorch_input, sample_session)
        for mcq in mcqs:
            assert mcq.question
            assert len(mcq.choices) == 4
            assert mcq.correct_answer in {"A", "B", "C", "D"}
            assert mcq.explanation

    @patch("studymind.agents.generator._llm_call", return_value=_MCQ_JSON)
    def test_difficulty_level_in_prompt(self, mock_llm, agent, pytorch_input, sample_session):
        agent.generate_mcqs(pytorch_input, sample_session)
        prompt = mock_llm.call_args_list[0][0][0]
        # sample_session has target_level=BEGINNER
        assert "beginner" in prompt

    @patch("studymind.agents.generator._llm_call", return_value=_MCQ_JSON)
    def test_topic_in_prompt(self, mock_llm, agent, pytorch_input, sample_session):
        agent.generate_mcqs(pytorch_input, sample_session)
        prompt = mock_llm.call_args_list[0][0][0]
        assert pytorch_input.topic in prompt

    @patch("studymind.agents.generator._llm_call", return_value=_MCQ_JSON)
    def test_mcq_system_prompt_used(self, mock_llm, agent, pytorch_input, sample_session):
        agent.generate_mcqs(pytorch_input, sample_session)
        _, kwargs = mock_llm.call_args
        assert "JSON array" in kwargs["system"]


# ── generate_mcqs — retry logic ──────────────────────────────────────────────


class TestGenerateMcqsRetry:
    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["not json", _MCQ_JSON],
    )
    def test_retries_once_on_invalid_json(self, mock_llm, agent, pytorch_input, sample_session):
        mcqs = agent.generate_mcqs(pytorch_input, sample_session)
        assert isinstance(mcqs, list)
        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["not json", _MCQ_JSON],
    )
    def test_retry_prompt_contains_correction_suffix(
        self, mock_llm, agent, pytorch_input, sample_session
    ):
        agent.generate_mcqs(pytorch_input, sample_session)
        first_prompt = mock_llm.call_args_list[0][0][0]
        retry_prompt = mock_llm.call_args_list[1][0][0]
        assert len(retry_prompt) > len(first_prompt)
        assert "JSON array" in retry_prompt

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["not json", "still not json"],
    )
    def test_raises_agent_error_after_double_failure(
        self, mock_llm, agent, pytorch_input, sample_session
    ):
        with pytest.raises(AgentError, match="failed to produce valid MCQs"):
            agent.generate_mcqs(pytorch_input, sample_session)
        assert mock_llm.call_count == 2

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=["not json", "still not json"],
    )
    def test_error_message_includes_topic(self, mock_llm, agent, pytorch_input, sample_session):
        with pytest.raises(AgentError) as exc_info:
            agent.generate_mcqs(pytorch_input, sample_session)
        assert pytorch_input.topic in str(exc_info.value)
