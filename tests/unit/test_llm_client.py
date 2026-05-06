"""
Test suite for llm_client.py.
Tests cover helper functions, routing logic, and all provider chat methods
(streaming + non-streaming, with and without tools).

Run with:
    pytest test_llm_client.py -v
"""

import json
import pytest
from google.genai import types
from unittest.mock import MagicMock, patch
from studymind.core.llm_client import (
    StudyMindLLMClient,
    _google_extract_tool_calls,
    _google_build_contents,
    _google_convert_tools,
)
from studymind.core.exceptions import UnsupportedProviderError


def _make_client(provider: str = "anthropic", model: str = "test-model"):
    """Instantiate StudyMindLLMClient while bypassing __init__ entirely."""

    client = StudyMindLLMClient.__new__(StudyMindLLMClient)
    client.provider = provider
    client.model = model
    # Stub every SDK sub-client so tests can inject mocks selectively.
    client.anthropic_client = MagicMock()
    client.openai_client = MagicMock()
    client.ollama_local_client = MagicMock()
    client.ollama_cloud_client = MagicMock()
    client.google_client = MagicMock()
    return client


SIMPLE_MESSAGES = [{"role": "user", "content": "Hello"}]

TOOL_DEF = [
    {
        "function": {
            "name": "get_weather",
            "description": "Get current weather",
            "parameters": {
                "type": "object",
                "properties": {"location": {"type": "string"}},
                "required": ["location"],
            },
        }
    }
]


# ===========================================================================
# 0. __init__
# ===========================================================================


class TestInit:
    @patch("studymind.core.llm_client.settings")
    @patch.object(StudyMindLLMClient, "_anthropic_client", return_value=MagicMock())
    @patch.object(StudyMindLLMClient, "_openai_client", return_value=MagicMock())
    @patch.object(StudyMindLLMClient, "_google_client", return_value=MagicMock())
    @patch.object(StudyMindLLMClient, "_ollama_client", return_value=MagicMock())
    def test_init_sets_provider_model_and_clients(
        self, mock_ollama, mock_google, mock_openai, mock_anthropic, mock_settings
    ):
        client = StudyMindLLMClient(provider="openai", model_name="gpt-4", api_key="key")
        assert client.provider == "openai"
        assert client.model == "gpt-4"
        assert client.openai_client is mock_openai.return_value

        client = StudyMindLLMClient(
            provider="anthropic", model_name="claude-sonnet-4.6", api_key="key"
        )
        assert client.provider == "anthropic"
        assert client.model == "claude-sonnet-4.6"
        assert client.anthropic_client is mock_anthropic.return_value

        client = StudyMindLLMClient(provider="google", model_name="gemini-3", api_key="key")
        assert client.provider == "google"
        assert client.model == "gemini-3"
        assert client.google_client is mock_google.return_value

        client = StudyMindLLMClient(provider="ollama-cloud", model_name="gemma4", api_key="key")
        assert client.provider == "ollama-cloud"
        assert client.model == "gemma4"
        assert client.ollama_cloud_client is mock_ollama.return_value

        client = StudyMindLLMClient(provider="ollama-local", model_name="gemma4", api_key="key")
        assert client.provider == "ollama-local"
        assert client.model == "gemma4"
        assert client.ollama_local_client is mock_ollama.return_value

        assert mock_ollama.call_count == 2
        mock_ollama.assert_any_call(host="local")
        mock_ollama.assert_any_call(host="cloud")


class TestGoogleBuildContents:
    def test_user_message_converted(self):
        result = _google_build_contents([{"role": "user", "content": "Hi"}])
        assert len(result) == 1
        assert result[0].role == "user"
        assert result[0].parts[0].text == "Hi"

    def test_assistant_role_mapped_to_model(self):
        result = _google_build_contents([{"role": "assistant", "content": "Hello"}])
        assert result[0].role == "model"

    def test_system_messages_are_skipped(self):
        msgs = [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "Ping"},
        ]
        result = _google_build_contents(msgs)
        assert len(result) == 1
        assert result[0].role == "user"

    def test_empty_list_returns_empty(self):
        assert _google_build_contents([]) == []

    def test_multiple_messages_preserve_order(self):
        msgs = [
            {"role": "user", "content": "A"},
            {"role": "assistant", "content": "B"},
            {"role": "user", "content": "C"},
        ]
        result = _google_build_contents(msgs)
        assert len(result) == 3
        assert [r.role for r in result] == ["user", "model", "user"]

    def test_only_system_messages_returns_empty(self):
        msgs = [{"role": "system", "content": "Sys prompt"}]
        assert _google_build_contents(msgs) == []


class TestGoogleExtractToolCalls:
    def _make_part(self, name=None, args=None, fc_id=None):
        part = MagicMock()
        if name is None:
            part.function_call = None
        else:
            fc = MagicMock()
            fc.name = name
            fc.args = args or {}
            fc.id = fc_id
            part.function_call = fc
        return part

    def test_yields_tool_call_dict(self):
        part = self._make_part(name="get_weather", args={"location": "Paris"}, fc_id="fc-1")
        results = list(_google_extract_tool_calls([part]))
        assert len(results) == 1
        assert results[0]["type"] == "tool_call"
        assert results[0]["name"] == "get_weather"
        assert results[0]["id"] == "fc-1"
        assert json.loads(results[0]["arguments"]) == {"location": "Paris"}

    def test_skips_parts_without_function_call(self):
        part = self._make_part()  # no function_call
        assert list(_google_extract_tool_calls([part])) == []

    def test_mixed_parts(self):
        parts = [
            self._make_part(),
            self._make_part(name="fn_a", args={"x": 1}),
            self._make_part(),
            self._make_part(name="fn_b", args={"y": 2}),
        ]
        results = list(_google_extract_tool_calls(parts))
        assert len(results) == 2
        assert results[0]["name"] == "fn_a"
        assert results[1]["name"] == "fn_b"

    def test_empty_fc_id_falls_back_to_empty_string(self):
        part = self._make_part(name="fn", fc_id=None)
        results = list(_google_extract_tool_calls([part]))
        assert results[0]["id"] == ""

    def test_non_dict_args_converted_to_string(self):
        part = self._make_part(name="fn")
        part.function_call.args = "raw-string"
        results = list(_google_extract_tool_calls([part]))
        assert results[0]["arguments"] == "raw-string"


class TestGoogleConvertTools:
    def test_converts_openai_tool_to_gemini_format(self):
        result = _google_convert_tools(TOOL_DEF)
        assert len(result) == 1
        assert isinstance(result[0], types.Tool)
        decl = result[0].function_declarations[0]
        assert decl.name == "get_weather"
        assert decl.description == "Get current weather"
        # Google SDK converts the JSON schema dict into a Schema object
        assert decl.parameters.type.value == "OBJECT"
        assert "location" in decl.parameters.required
        assert decl.parameters.properties["location"].type.value == "STRING"

    def test_empty_tools_returns_empty_list(self):
        result = _google_convert_tools([])
        assert len(result) == 1
        assert isinstance(result[0], types.Tool)
        assert result[0].function_declarations == []


class TestChatRouting:
    @pytest.mark.parametrize(
        "provider,method",
        [
            ("anthropic", "_anthropic_chat"),
            ("openai", "_openai_chat"),
            ("google", "_google_chat"),
        ],
    )
    def test_routes_to_correct_method(self, mocker, provider, method):
        client = _make_client(provider)
        mock = mocker.patch.object(client, method, return_value=iter(["ok"]))
        list(client.chat(SIMPLE_MESSAGES))
        mock.assert_called_once()

    @pytest.mark.parametrize(
        "provider,attr",
        [
            ("ollama-local", "_ollama_chat"),
            ("ollama-cloud", "_ollama_chat"),
        ],
    )
    def test_ollama_routing(self, mocker, provider, attr):
        client = _make_client(provider)
        mock = mocker.patch.object(client, attr, return_value=iter(["ok"]))
        list(client.chat(SIMPLE_MESSAGES))
        mock.assert_called_once()

    def test_ollama_local_passes_correct_host(self, mocker):
        client = _make_client("ollama-local")
        mock = mocker.patch.object(client, "_ollama_chat", return_value=iter([]))
        list(client.chat(SIMPLE_MESSAGES))
        assert mock.call_args.kwargs.get("host") == "local"

    def test_ollama_cloud_passes_correct_host(self, mocker):
        client = _make_client("ollama-cloud")
        mock = mocker.patch.object(client, "_ollama_chat", return_value=iter([]))
        list(client.chat(SIMPLE_MESSAGES))
        assert mock.call_args.kwargs.get("host") == "cloud"

    def test_unsupported_provider_raises(self):
        client = _make_client("bogus")
        with pytest.raises(UnsupportedProviderError):
            list(client.chat(SIMPLE_MESSAGES))

    def test_stream_kwarg_forwarded(self, mocker):
        client = _make_client("openai")
        mock = mocker.patch.object(client, "_openai_chat", return_value=iter([]))
        list(client.chat(SIMPLE_MESSAGES, stream=False))
        mock.assert_called_once_with(SIMPLE_MESSAGES, stream=False, tools=None)

    def test_tools_kwarg_forwarded(self, mocker):
        client = _make_client("anthropic")
        mock = mocker.patch.object(client, "_anthropic_chat", return_value=iter([]))
        list(client.chat(SIMPLE_MESSAGES, tools=TOOL_DEF))
        mock.assert_called_once_with(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF)


class TestOpenAIChat:
    # --- Non-streaming ---

    def _fake_non_stream_response(self, content="Hi!", tool_calls=None):
        msg = MagicMock()
        msg.content = content
        msg.tool_calls = tool_calls
        resp = MagicMock()
        resp.choices = [MagicMock(message=msg)]
        return resp

    def test_non_streaming_yields_text(self):
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            "Hello!"
        )
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=False))
        assert result == ["Hello!"]

    def test_non_streaming_no_content_yields_nothing(self):
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            content=None
        )
        assert list(client._openai_chat(SIMPLE_MESSAGES, stream=False)) == []

    def test_non_streaming_with_tools_yields_text_dict(self):
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            "Some text"
        )
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert result == [{"type": "text", "content": "Some text"}]

    def test_non_streaming_with_tool_calls(self):
        tc = MagicMock()
        tc.id = "call-1"
        tc.function.name = "get_weather"
        tc.function.arguments = '{"location": "Rome"}'
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            content=None, tool_calls=[tc]
        )
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert result == [
            {
                "type": "tool_call",
                "id": "call-1",
                "name": "get_weather",
                "arguments": '{"location": "Rome"}',
            }
        ]

    def test_non_streaming_multiple_tool_calls(self):
        tc1 = MagicMock()
        tc1.id = "call-1"
        tc1.function.name = "get_weather"
        tc1.function.arguments = '{"location": "Rome"}'
        tc2 = MagicMock()
        tc2.id = "call-2"
        tc2.function.name = "get_time"
        tc2.function.arguments = '{"timezone": "CET"}'
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            content=None, tool_calls=[tc1, tc2]
        )
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert len(result) == 2
        assert result[0]["name"] == "get_weather"
        assert result[1]["name"] == "get_time"

    def test_non_streaming_mixed_text_and_tool_calls(self):
        tc = MagicMock()
        tc.id = "call-1"
        tc.function.name = "get_weather"
        tc.function.arguments = '{"location": "Rome"}'
        client = _make_client("openai")
        client.openai_client.chat.completions.create.return_value = self._fake_non_stream_response(
            content="Here's the weather", tool_calls=[tc]
        )
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert len(result) == 2
        assert result[0] == {"type": "text", "content": "Here's the weather"}
        assert result[1]["type"] == "tool_call"
        assert result[1]["name"] == "get_weather"

    # --- Streaming ---

    def _stream_chunk(self, content=None, tool_calls=None):
        delta = MagicMock()
        delta.content = content
        delta.tool_calls = tool_calls
        chunk = MagicMock()
        chunk.choices = [MagicMock(delta=delta)]
        return chunk

    def test_streaming_yields_text_chunks(self):
        client = _make_client("openai")
        chunks = [self._stream_chunk("Hello"), self._stream_chunk(" world")]
        client.openai_client.chat.completions.create.return_value = iter(chunks)
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=True))
        assert result == ["Hello", " world"]

    def test_streaming_none_content_not_yielded(self):
        client = _make_client("openai")
        chunks = [self._stream_chunk(None), self._stream_chunk("Hi")]
        client.openai_client.chat.completions.create.return_value = iter(chunks)
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=True))
        assert result == ["Hi"]

    def test_streaming_with_tools_yields_text_dict(self):
        client = _make_client("openai")
        chunks = [self._stream_chunk("Answer")]
        client.openai_client.chat.completions.create.return_value = iter(chunks)
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert result == [{"type": "text", "content": "Answer"}]

    def test_streaming_assembles_tool_call_fragments(self):
        """Tool call arguments arrive in fragments; they should be concatenated."""

        def make_tc_delta(index, tc_id=None, name=None, arguments=None):
            tc = MagicMock()
            tc.index = index
            tc.id = tc_id
            tc.function = MagicMock()
            tc.function.name = name
            tc.function.arguments = arguments
            return tc

        client = _make_client("openai")
        chunks = [
            self._stream_chunk(
                tool_calls=[make_tc_delta(0, tc_id="id-1", name="get_weather", arguments='{"loc')]
            ),
            self._stream_chunk(tool_calls=[make_tc_delta(0, arguments='ation": "Oslo"}')]),
            self._stream_chunk(),  # final chunk, no content or tool calls
        ]
        client.openai_client.chat.completions.create.return_value = iter(chunks)
        result = list(client._openai_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert result == [
            {
                "type": "tool_call",
                "id": "id-1",
                "name": "get_weather",
                "arguments": '{"location": "Oslo"}',
            }
        ]

    def test_sdk_exception_bubbles_up(self):
        client = _make_client("openai")
        client.openai_client.chat.completions.create.side_effect = RuntimeError("API down")
        with pytest.raises(RuntimeError, match="API down"):
            list(client._openai_chat(SIMPLE_MESSAGES, stream=False))


class TestAnthropicChat:
    # --- Non-streaming ---

    def _text_block(self, text):
        b = MagicMock()
        b.type = "text"
        b.text = text
        return b

    def _tool_block(self, block_id, name, input_dict):
        b = MagicMock()
        b.type = "tool_use"
        b.id = block_id
        b.name = name
        b.input = input_dict
        return b

    def test_non_streaming_text(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [self._text_block("Hello!")]
        client.anthropic_client.messages.create.return_value = resp
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False))
        assert result == ["Hello!"]

    def test_non_streaming_text_with_tools(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [self._text_block("Here is the answer")]
        client.anthropic_client.messages.create.return_value = resp
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert result == [{"type": "text", "content": "Here is the answer"}]

    def test_non_streaming_tool_call(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [self._tool_block("bid-1", "get_weather", {"location": "Berlin"})]
        client.anthropic_client.messages.create.return_value = resp
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert result == [
            {
                "type": "tool_call",
                "id": "bid-1",
                "name": "get_weather",
                "arguments": json.dumps({"location": "Berlin"}),
            }
        ]

    def test_non_streaming_multiple_tool_calls(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [
            self._tool_block("bid-1", "get_weather", {"location": "Berlin"}),
            self._tool_block("bid-2", "get_time", {"timezone": "CET"}),
        ]
        client.anthropic_client.messages.create.return_value = resp
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert len(result) == 2
        assert result[0]["name"] == "get_weather"
        assert result[1]["name"] == "get_time"

    def test_non_streaming_no_tool_call_without_tools(self):
        """tool_use blocks should be ignored when tools=None."""
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [self._tool_block("x", "fn", {})]
        client.anthropic_client.messages.create.return_value = resp
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, tools=None))
        assert result == []

    def test_max_tokens_forwarded(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = [self._text_block("ok")]
        client.anthropic_client.messages.create.return_value = resp
        list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, max_tokens=4096))
        kwargs = client.anthropic_client.messages.create.call_args.kwargs
        assert kwargs["max_tokens"] == 4096

    def test_tools_are_converted_to_anthropic_format(self):
        client = _make_client("anthropic")
        resp = MagicMock()
        resp.content = []
        client.anthropic_client.messages.create.return_value = resp
        list(client._anthropic_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        kwargs = client.anthropic_client.messages.create.call_args.kwargs
        sent_tools = kwargs["tools"]
        assert len(sent_tools) == 1
        assert sent_tools[0]["name"] == "get_weather"
        assert sent_tools[0]["description"] == "Get current weather"
        assert sent_tools[0]["input_schema"] == {
            "type": "object",
            "properties": {"location": {"type": "string"}},
            "required": ["location"],
        }

    # --- Streaming ---

    def _event(self, etype, **kwargs):
        ev = MagicMock()
        ev.type = etype
        for k, v in kwargs.items():
            setattr(ev, k, v)
        return ev

    def test_streaming_text_delta(self):
        client = _make_client("anthropic")
        delta = MagicMock()
        delta.type = "text_delta"
        delta.text = "Hello"
        events = [self._event("content_block_delta", delta=delta)]
        client.anthropic_client.messages.create.return_value = iter(events)
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=True))
        assert result == ["Hello"]

    def test_streaming_text_delta_with_tools_yields_dict(self):
        client = _make_client("anthropic")
        delta = MagicMock()
        delta.type = "text_delta"
        delta.text = "Result"
        events = [self._event("content_block_delta", delta=delta)]
        client.anthropic_client.messages.create.return_value = iter(events)
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert result == [{"type": "text", "content": "Result"}]

    def test_streaming_assembles_tool_call(self):
        cb_start = self._event("content_block_start")
        cb_start.content_block = MagicMock()
        cb_start.content_block.type = "tool_use"
        cb_start.content_block.id = "tid-1"
        cb_start.content_block.name = "get_weather"

        delta_json_1 = MagicMock()
        delta_json_1.type = "input_json_delta"
        delta_json_1.partial_json = '{"location":'
        ev_delta_1 = self._event("content_block_delta", delta=delta_json_1)

        delta_json_2 = MagicMock()
        delta_json_2.type = "input_json_delta"
        delta_json_2.partial_json = ' "London"}'
        ev_delta_2 = self._event("content_block_delta", delta=delta_json_2)

        cb_stop = self._event("content_block_stop")

        client = _make_client("anthropic")
        client.anthropic_client.messages.create.return_value = iter(
            [cb_start, ev_delta_1, ev_delta_2, cb_stop]
        )
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert result == [
            {
                "type": "tool_call",
                "id": "tid-1",
                "name": "get_weather",
                "arguments": '{"location": "London"}',
            }
        ]

    def test_streaming_stop_without_current_tool_does_not_yield(self):
        """content_block_stop with no active tool should not produce output."""
        cb_stop = self._event("content_block_stop")
        client = _make_client("anthropic")
        client.anthropic_client.messages.create.return_value = iter([cb_stop])
        result = list(client._anthropic_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert result == []


class TestOllamaChat:
    def _make_part(self, content=None, tool_calls=None):
        msg = MagicMock()
        msg.content = content
        msg.tool_calls = tool_calls
        part = MagicMock()
        part.message = msg
        return part

    def _make_tc(self, name, arguments, tc_id=None):
        tc = MagicMock()
        tc.function = MagicMock()
        tc.function.name = name
        tc.function.arguments = arguments
        tc.id = tc_id
        return tc

    # --- host validation ---

    def test_invalid_host_raises(self):
        client = _make_client("ollama-local")
        with pytest.raises(ValueError, match="local.*cloud"):
            list(client._ollama_chat(SIMPLE_MESSAGES, host="bad"))

    # --- Non-streaming ---

    def test_non_streaming_text_local(self):
        client = _make_client("ollama-local")
        part = self._make_part(content="Hi there")
        client.ollama_local_client.chat.return_value = part
        result = list(client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False))
        assert result == ["Hi there"]

    def test_non_streaming_text_cloud(self):
        client = _make_client("ollama-cloud")
        part = self._make_part(content="Cloud response")
        client.ollama_cloud_client.chat.return_value = part
        result = list(client._ollama_chat(SIMPLE_MESSAGES, host="cloud", stream=False))
        assert result == ["Cloud response"]

    def test_non_streaming_with_tools_yields_text_dict(self):
        client = _make_client("ollama-local")
        part = self._make_part(content="Answer")
        client.ollama_local_client.chat.return_value = part
        result = list(
            client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False, tools=TOOL_DEF)
        )
        assert result == [{"type": "text", "content": "Answer"}]

    def test_non_streaming_tool_calls(self):
        client = _make_client("ollama-local")
        tc = self._make_tc("get_weather", '{"location": "Oslo"}', tc_id="t1")
        part = self._make_part(content=None, tool_calls=[tc])
        client.ollama_local_client.chat.return_value = part
        result = list(
            client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False, tools=TOOL_DEF)
        )
        assert result == [
            {
                "type": "tool_call",
                "id": "t1",
                "name": "get_weather",
                "arguments": '{"location": "Oslo"}',
            }
        ]

    def test_non_streaming_tool_call_id_fallback(self):
        """When tc.id is None a generated id should be used."""
        client = _make_client("ollama-local")
        tc = self._make_tc("fn", "{}", tc_id=None)
        part = self._make_part(content=None, tool_calls=[tc])
        client.ollama_local_client.chat.return_value = part
        result = list(
            client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False, tools=TOOL_DEF)
        )
        assert result[0]["id"].startswith("fn_")

    # --- Streaming ---

    def test_streaming_yields_text_chunks(self):
        client = _make_client("ollama-local")
        parts = [self._make_part("Hello"), self._make_part(" world")]
        client.ollama_local_client.chat.return_value = iter(parts)
        result = list(client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=True))
        assert result == ["Hello", " world"]

    def test_streaming_text_cloud(self):
        client = _make_client("ollama-cloud")
        parts = [self._make_part("Cloud"), self._make_part(" stream")]
        client.ollama_cloud_client.chat.return_value = iter(parts)
        result = list(client._ollama_chat(SIMPLE_MESSAGES, host="cloud", stream=True))
        assert result == ["Cloud", " stream"]

    def test_streaming_tool_calls_yielded(self):
        client = _make_client("ollama-local")
        tc = self._make_tc("get_weather", '{"location": "NYC"}', tc_id="tc-1")
        parts = [self._make_part(content=None, tool_calls=[tc])]
        client.ollama_local_client.chat.return_value = iter(parts)
        result = list(
            client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=True, tools=TOOL_DEF)
        )
        assert result == [
            {
                "type": "tool_call",
                "id": "tc-1",
                "name": "get_weather",
                "arguments": '{"location": "NYC"}',
            }
        ]

    def test_streaming_no_content_not_yielded(self):
        client = _make_client("ollama-local")
        parts = [self._make_part(content=None, tool_calls=None)]
        client.ollama_local_client.chat.return_value = iter(parts)
        result = list(client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=True))
        assert result == []

    def test_tools_passed_to_sdk_client(self):
        client = _make_client("ollama-local")
        part = self._make_part(content="ok")
        client.ollama_local_client.chat.return_value = part
        list(client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False, tools=TOOL_DEF))
        call_kwargs = client.ollama_local_client.chat.call_args.kwargs
        assert call_kwargs.get("tools") == TOOL_DEF

    def test_no_tools_arg_not_passed_to_sdk_client(self):
        client = _make_client("ollama-local")
        part = self._make_part(content="ok")
        client.ollama_local_client.chat.return_value = part
        list(client._ollama_chat(SIMPLE_MESSAGES, host="local", stream=False, tools=None))
        call_kwargs = client.ollama_local_client.chat.call_args.kwargs
        assert "tools" not in call_kwargs


class TestGoogleChat:
    def _make_chunk(self, text=None, candidates=None):
        chunk = MagicMock()
        chunk.text = text
        chunk.candidates = candidates or []
        return chunk

    def test_non_streaming_yields_text(self):
        client = _make_client("google")
        chunk = self._make_chunk(text="Gemini here")
        client.google_client.models.generate_content.return_value = chunk
        result = list(client._google_chat(SIMPLE_MESSAGES, stream=False))
        assert result == ["Gemini here"]

    def test_non_streaming_with_tools_yields_text_dict(self):
        client = _make_client("google")
        chunk = self._make_chunk(text="Answer")
        client.google_client.models.generate_content.return_value = chunk
        result = list(client._google_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert result == [{"type": "text", "content": "Answer"}]

    def test_non_streaming_tool_calls_extracted(self):
        client = _make_client("google")
        fc = MagicMock()
        fc.name = "get_weather"
        fc.args = {"location": "Tokyo"}
        fc.id = "fc-42"
        part = MagicMock()
        part.function_call = fc
        content = MagicMock()
        content.parts = [part]
        candidate = MagicMock()
        candidate.content = content
        chunk = self._make_chunk(text=None, candidates=[candidate])
        client.google_client.models.generate_content.return_value = chunk
        result = list(client._google_chat(SIMPLE_MESSAGES, stream=False, tools=TOOL_DEF))
        assert len(result) == 1
        assert result[0]["type"] == "tool_call"
        assert result[0]["name"] == "get_weather"
        assert json.loads(result[0]["arguments"]) == {"location": "Tokyo"}

    def test_streaming_yields_text_chunks(self):
        client = _make_client("google")
        chunks = [self._make_chunk("Hello"), self._make_chunk(" world")]
        client.google_client.models.generate_content_stream.return_value = iter(chunks)
        result = list(client._google_chat(SIMPLE_MESSAGES, stream=True))
        assert result == ["Hello", " world"]

    def test_system_instruction_extracted(self):
        client = _make_client("google")
        msgs = [
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "Hi"},
        ]
        chunk = self._make_chunk(text="ok")
        client.google_client.models.generate_content_stream.return_value = iter([chunk])
        list(client._google_chat(msgs, stream=True))
        call_kwargs = client.google_client.models.generate_content_stream.call_args.kwargs
        assert call_kwargs["config"].system_instruction == "Be brief."

    def test_no_system_message_gives_none_instruction(self):
        client = _make_client("google")
        chunk = self._make_chunk(text="ok")
        client.google_client.models.generate_content_stream.return_value = iter([chunk])
        list(client._google_chat(SIMPLE_MESSAGES, stream=True))
        call_kwargs = client.google_client.models.generate_content_stream.call_args.kwargs
        assert call_kwargs["config"].system_instruction is None

    def test_max_tokens_forwarded(self):
        client = _make_client("google")
        chunk = self._make_chunk(text="ok")
        client.google_client.models.generate_content.return_value = chunk
        list(client._google_chat(SIMPLE_MESSAGES, stream=False, max_tokens=512))
        call_kwargs = client.google_client.models.generate_content.call_args.kwargs
        assert call_kwargs["config"].max_output_tokens == 512

    def test_streaming_no_text_not_yielded(self):
        client = _make_client("google")
        chunk = self._make_chunk(text=None)
        client.google_client.models.generate_content_stream.return_value = iter([chunk])
        result = list(client._google_chat(SIMPLE_MESSAGES, stream=True))
        assert result == []

    def test_streaming_tool_calls_extracted(self):
        client = _make_client("google")

        # Build a fake candidate with a function_call part
        fc = MagicMock()
        fc.name = "get_weather"
        fc.args = {"location": "Tokyo"}
        fc.id = "fc-42"

        part = MagicMock()
        part.function_call = fc

        content = MagicMock()
        content.parts = [part]

        candidate = MagicMock()
        candidate.content = content

        chunk = self._make_chunk(text=None, candidates=[candidate])
        client.google_client.models.generate_content_stream.return_value = iter([chunk])

        result = list(client._google_chat(SIMPLE_MESSAGES, stream=True, tools=TOOL_DEF))
        assert len(result) == 1
        assert result[0]["type"] == "tool_call"
        assert result[0]["name"] == "get_weather"


# ===========================================================================
# 7. Client factories
# ===========================================================================


class TestClientFactories:
    @patch("studymind.core.llm_client.anthropic.Anthropic")
    def test_anthropic_client_created_with_api_key(self, mock_anthropic):
        with patch("studymind.core.llm_client.settings") as mock_settings:
            mock_settings.anthropic_api_key = "ant-key"
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            client._anthropic_client()
            mock_anthropic.assert_called_once_with(api_key="ant-key")

    @patch("studymind.core.llm_client.openai.OpenAI")
    def test_openai_client_created_with_api_key(self, mock_openai):
        with patch("studymind.core.llm_client.settings") as mock_settings:
            mock_settings.openai_api_key = "oai-key"
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            client._openai_client()
            mock_openai.assert_called_once_with(api_key="oai-key")

    @patch("studymind.core.llm_client.genai.Client")
    def test_google_client_created_with_api_key(self, mock_genai):
        with patch("studymind.core.llm_client.settings") as mock_settings:
            mock_settings.gemini_api_key = "gem-key"
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            client._google_client()
            mock_genai.assert_called_once_with(api_key="gem-key")

    @patch("studymind.core.llm_client.Client")
    def test_ollama_local_client_uses_localhost(self, mock_ollama):
        with patch("studymind.core.llm_client.settings"):
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            client._ollama_client(host="local")
            mock_ollama.assert_called_once_with(host="https://localhost:11434")

    @patch("studymind.core.llm_client.Client")
    def test_ollama_cloud_client_uses_bearer_token(self, mock_ollama):
        with patch("studymind.core.llm_client.settings") as mock_settings:
            mock_settings.ollama_api_key = "oll-key"
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            client._ollama_client(host="cloud")
            mock_ollama.assert_called_once_with(
                host="https://ollama.com",
                headers={"Authorization": "Bearer oll-key"},
            )

    @patch("studymind.core.llm_client.Client")
    def test_ollama_cloud_no_api_key_raises(self, mock_ollama):
        with patch("studymind.core.llm_client.settings") as mock_settings:
            mock_settings.ollama_api_key = None
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            with pytest.raises(ValueError):
                client._ollama_client(host="cloud")

    def test_ollama_invalid_host_raises(self):
        with patch("studymind.core.llm_client.settings"):
            client = StudyMindLLMClient.__new__(StudyMindLLMClient)
            with pytest.raises(ValueError):
                client._ollama_client(host="remote")
