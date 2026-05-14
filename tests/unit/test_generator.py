"""
Unit tests for agents.generator — SM-020, SM-021, SM-022
Owner: Semrawit Haile
"""
# Unit Test SM-020.

from __future__ import annotations

from unittest.mock import patch

import pytest
from studymind.agents.generator import GeneratorAgent, _extract_mermaid, _validate_mermaid
from studymind.core.exceptions import AgentError
from studymind.core.schemas import AnalyzerOutput, MindMapOutput

# ── Fixtures ──────────────────────────────────────────────────────────────────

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
        source_chunks=["pytorch.org/docs/nn.Module"],
    )


@pytest.fixture
def transformer_input() -> AnalyzerOutput:
    return AnalyzerOutput(
        topic="Transformer attention",
        summary=TRANSFORMER_SUMMARY,
        source_chunks=["arxiv.org/abs/1706.03762"],
    )


# ── Helper unit tests ─────────────────────────────────────────────────────────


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
        # Every leaf line should contain [why: or [how:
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
        side_effect=[
            "No fence.",
            "Still no fence.",
        ],
    )
    def test_error_message_includes_topic(self, mock_llm, agent, pytorch_input):
        with pytest.raises(AgentError) as exc_info:
            agent.generate_mindmap(pytorch_input)
        assert "PyTorch nn.Module hierarchy" in str(exc_info.value)

    @patch(
        "studymind.agents.generator._llm_call",
        side_effect=[
            "No fence.",
            "Still no fence.",
        ],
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
