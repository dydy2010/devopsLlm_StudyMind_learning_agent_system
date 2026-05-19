"""
LLM Client wrapper — SM-003
Owner: Robin Girardin
"""

# TODO: Small tests
# TODO: Update documentation

import json
import time
from collections.abc import Generator
from typing import Any, Literal, TypeAlias

import anthropic
import openai
from google import genai
from google.genai import types
from ollama import Client

from studymind.core.config import settings
from studymind.core.exceptions import UnsupportedProviderError

Provider: TypeAlias = Literal["openai", "anthropic", "ollama-local", "ollama-cloud", "google"]


def _google_build_contents(messages: list[dict[str, str]]) -> list[types.Content]:
    """Convert common message format to Google GenAI content types.

    Args:
        messages: A list of message dictionaries with "role" and "content" keys.
            Supported roles are "user", and "assistant". System
            messages are skipped.

    Returns:
        A list of google.genai.types.Content objects suitable for the Gemini
        API, with roles mapped to "user" or "model".
    """
    contents = []
    for msg in messages:
        if msg["role"] == "system":
            continue

        contents.append(
            types.Content(
                role="user" if msg["role"] == "user" else "model",
                parts=[types.Part(text=msg["content"])],
            )
        )

    return contents


def _convert_json_schema_to_google(schema: dict | None) -> types.Schema | None:
    """Convert a JSON Schema dict to a Google GenAI Schema object.

    Args:
        schema: A JSON Schema dictionary (e.g. tool parameters).

    Returns:
        A ``google.genai.types.Schema`` instance, or *None* if the input
        schema is empty.
    """
    if not schema:
        return None

    type_map = {
        "object": "OBJECT",
        "array": "ARRAY",
        "string": "STRING",
        "integer": "INTEGER",
        "number": "NUMBER",
        "boolean": "BOOLEAN",
    }

    schema_type = type_map.get(schema.get("type", "object"), "OBJECT")
    properties: dict[str, types.Schema] | None = {}
    if "properties" in schema:
        for key, prop in schema["properties"].items():
            converted = _convert_json_schema_to_google(prop)
            if converted is not None:
                properties[key] = converted
    if not properties:
        properties = None

    required = schema.get("required", None)
    items = _convert_json_schema_to_google(schema.get("items"))
    description = schema.get("description")
    enum = schema.get("enum")

    kwargs: dict[str, Any] = {"type": schema_type}
    if properties:
        kwargs["properties"] = properties
    if required:
        kwargs["required"] = required
    if items:
        kwargs["items"] = items
    if description:
        kwargs["description"] = description
    if enum:
        kwargs["enum"] = enum

    return types.Schema(**kwargs)


def _google_convert_tools(tools: list[dict]) -> list[types.Tool]:
    """Helper function to convert OpenAI tools to
    Gemini Developer API format."""
    declarations = [
        types.FunctionDeclaration(
            name=t["function"]["name"],
            description=t["function"]["description"],
            parameters=_convert_json_schema_to_google(t["function"].get("parameters")),
        )
        for t in tools
    ]
    return [types.Tool(function_declarations=declarations)]


def _google_extract_tool_calls(parts) -> Generator[dict, None, None]:
    """Reusable function to extract tool calls."""
    for part in parts:
        fc = part.function_call
        if fc:
            yield {
                "type": "tool_call",
                "id": getattr(fc, "id", "") or "",
                "name": fc.name,
                "arguments": json.dumps(fc.args) if isinstance(fc.args, dict) else str(fc.args),
            }


class StudyMindLLMClient:
    """Unified LLM client wrapper for multiple providers.

    Provides a consistent interface for streaming chat completions across
    Anthropic, OpenAI, Ollama (local & cloud), and Google Gemini.
    """

    def __init__(
        self,
        provider: Provider,
        model_name: str,
    ) -> None:
        """Initialize the LLM client for the selected provider.

        Args:
            provider: The LLM provider to use.
            model_name: The model identifier to request.
            api_key: API key for the chosen provider (currently stored but
                provider-specific keys are read from settings).
        """
        self.provider = provider
        self.model = model_name

        if provider == "anthropic":
            self.anthropic_client = self._anthropic_client()
        elif provider == "openai":
            self.openai_client = self._openai_client()
        elif provider == "ollama-cloud":
            self.ollama_cloud_client = self._ollama_client(host="cloud")
        elif provider == "ollama-local":
            self.ollama_local_client = self._ollama_client(host="local")
        elif provider == "google":
            self.google_client = self._google_client()
        else:
            raise UnsupportedProviderError()

    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = True,
        tools: list[dict] | None = None,
    ) -> Generator[str | dict[str, Any], None, None]:
        """Route chat messages to the configured provider.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            stream: Whether to stream the response token by token.
            tools: Optional list of tool definitions in OpenAI-compatible format.
                When provided, the client yields structured dictionaries
                instead of plain strings.

        Yields:
            Text chunks from the model response when ``tools`` is *None*.
            When ``tools`` is provided, yields dictionaries:
            ``{"type": "text", "content": "..."}`` or
            ``{"type": "tool_call", "id": "...", "name": "...", "arguments": "..."}``.

        Raises:
            UnsupportedProviderError: If the configured provider is not
                recognised.
        """
        if self.provider == "anthropic":
            yield from self._anthropic_chat(messages, stream=stream, tools=tools)
        elif self.provider == "openai":
            yield from self._openai_chat(messages, stream=stream, tools=tools)
        elif self.provider == "ollama-cloud":
            yield from self._ollama_chat(messages, host="cloud", stream=stream, tools=tools)
        elif self.provider == "ollama-local":
            yield from self._ollama_chat(messages, host="local", stream=stream, tools=tools)
        elif self.provider == "google":
            yield from self._google_chat(messages, stream=stream, tools=tools)
        else:
            raise UnsupportedProviderError()

    def _ollama_chat(
        self,
        messages: list[dict[str, str]],
        host: Literal["local", "cloud"],
        stream: bool = True,
        tools: list[dict] | None = None,
    ) -> Generator[str | dict[str, Any], None, None]:
        """Stream or fetch a chat completion from an Ollama host.
        Support tool calling.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            host: Which Ollama deployment to target ("local" or "cloud").
            stream: Whether to stream the response.
            tools: Optional list of tool definitions in OpenAI-compatible format.

        Yields:
            Text chunks when streaming (plain strings if ``tools`` is *None*),
            or structured dictionaries when tools are provided.
            For non-streaming, yields the full response text or structured
            dictionaries.

        Raises:
            ValueError: If ``host`` is not "local" or "cloud".
        """
        if host not in ("local", "cloud"):
            raise ValueError("Host must be either 'local' or 'cloud'")

        client = self.ollama_local_client if host == "local" else self.ollama_cloud_client
        kwargs = {"model": self.model, "messages": messages, "stream": stream}
        if tools:
            kwargs["tools"] = tools

        response = client.chat(**kwargs)

        # Normalise: wrap non-streaming response in an iterable so the
        # loop below handles both cases identically.
        parts = response if stream else [response]

        for part in parts:
            msg = part.message

            if msg.content:
                yield msg.content if not tools else {"type": "text", "content": msg.content}

            if tools and msg.tool_calls:
                for tc in msg.tool_calls:
                    args = tc.function.arguments
                    yield {
                        "type": "tool_call",
                        "id": getattr(tc, "id", None) or f"{tc.function.name}_{id(tc)}",
                        "name": tc.function.name,
                        "arguments": args,
                    }

    def _anthropic_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        stream: bool = True,
        tools: list[dict] | None = None,
    ) -> Generator[str | dict[str, Any], None, None]:
        """Stream or fetch a chat completion from Anthropic.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            max_tokens: Maximum number of tokens to generate.
            stream: Whether to stream the response.
            tools: Optional list of tool definitions in OpenAI-compatible format.

        Yields:
            Text chunks when streaming (plain strings if ``tools`` is *None*),
            or structured dictionaries when tools are provided.
            For non-streaming, yields the full response text or structured
            dictionaries.
        """
        anthropic_tools = None
        if tools:
            anthropic_tools = [
                {
                    "name": tool["function"]["name"],
                    "description": tool["function"]["description"],
                    "input_schema": tool["function"]["parameters"],
                }
                for tool in tools
            ]

        system_instruction = next((m["content"] for m in messages if m["role"] == "system"), None)
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            "stream": stream,
            "system": system_instruction,
        }
        if tools:
            kwargs["tools"] = anthropic_tools

        response = self.anthropic_client.messages.create(**kwargs)

        if not stream:
            for block in response.content:
                if block.type == "text":
                    yield block.text if not tools else {"type": "text", "content": block.text}
                elif block.type == "tool_use" and tools:
                    yield {
                        "type": "tool_call",
                        "id": block.id,
                        "name": block.name,
                        "arguments": json.dumps(block.input),
                    }
        else:
            # Streaming path
            # The same method as in ``self._ollama_chat()`` is
            # not possible since Anthropic SDK requires additional handling
            current_tool: dict | None = None
            partial_json = ""

            for event in response:
                if event.type == "content_block_start" and event.content_block.type == "tool_use":
                    current_tool = {"id": event.content_block.id, "name": event.content_block.name}
                    partial_json = ""

                elif event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        yield (
                            {"type": "text", "content": event.delta.text}
                            if tools
                            else event.delta.text
                        )
                    elif event.delta.type == "input_json_delta":
                        partial_json += event.delta.partial_json

                elif event.type == "content_block_stop" and current_tool is not None:
                    yield {
                        "type": "tool_call",
                        "id": current_tool["id"],
                        "name": current_tool["name"],
                        "arguments": partial_json,
                    }
                    current_tool = None
                    partial_json = ""

    def _openai_chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = True,
        tools: list[dict] | None = None,
    ) -> Generator[str | dict[str, Any], None, None]:
        """Stream or fetch a chat completion from OpenAI.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            stream: Whether to stream the response.
            tools: Optional list of tool definitions in OpenAI-compatible format.

        Yields:
            Text chunks when streaming (plain strings if ``tools`` is *None*),
            or structured dictionaries when tools are provided.
            For non-streaming, yields the full response text or structured
            dictionaries.
        """
        kwargs = {"model": self.model, "messages": messages, "stream": stream}
        if tools:
            kwargs["tools"] = tools

        response = self.openai_client.chat.completions.create(**kwargs)

        if not stream:
            msg = response.choices[0].message
            if msg.content:
                yield msg.content if not tools else {"type": "text", "content": msg.content}
            if tools and msg.tool_calls:
                for tc in msg.tool_calls:
                    yield {
                        "type": "tool_call",
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    }
        else:
            # Streaming path
            # Tool call fragments are assembled by index across chunks before yielding.
            # This is specific to OpenAI Python Client
            accumulated_tools: dict[int, dict[str, str]] = {}

            for chunk in response:
                delta = chunk.choices[0].delta

                if delta.content is not None:
                    yield {"type": "text", "content": delta.content} if tools else delta.content

                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        slot = accumulated_tools.setdefault(
                            tc.index, {"id": "", "name": "", "arguments": ""}
                        )
                        if tc.id:
                            slot["id"] = tc.id
                        if tc.function.name:
                            slot["name"] = tc.function.name
                        if tc.function.arguments:
                            slot["arguments"] += tc.function.arguments

            for idx in sorted(accumulated_tools):
                yield {"type": "tool_call", **accumulated_tools[idx]}

    def _google_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        stream: bool = True,
        tools: list[dict] | None = None,
    ) -> Generator[str | dict[str, Any], None, None]:
        """Stream or fetch a chat completion from Google Gemini.

        Args:
            messages: A list of message dictionaries with "role" and "content".
                System messages are extracted and passed as
                ``system_instruction``.
            max_tokens: Maximum number of output tokens.
            stream: Whether to stream the response.
            tools: Optional list of tool definitions in OpenAI-compatible format.

        Yields:
            Text chunks when streaming (plain strings if ``tools`` is *None*),
            or structured dictionaries when tools are provided.
            For non-streaming, yields the full response text or structured
            dictionaries.
        """

        system_instruction = next((m["content"] for m in messages if m["role"] == "system"), None)
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            system_instruction=system_instruction,
            tools=_google_convert_tools(tools) if tools else None,
        )
        contents = _google_build_contents(messages)

        # Retry on transient Google errors (503/429)
        last_err = None
        for attempt in range(3):
            try:
                chunks = (
                    self.google_client.models.generate_content_stream
                    if stream
                    # Wrap in a list so both paths are iterable
                    else lambda **kw: [self.google_client.models.generate_content(**kw)]
                )(model=self.model, contents=contents, config=config)
                break  # success — exit retry loop
            except Exception as exc:
                msg = str(exc)
                if "503" in msg or "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    last_err = exc
                    time.sleep(2)
                    continue
                raise  # non-retryable error — fail fast
        else:
            raise last_err  # all 3 attempts failed

        for chunk in chunks:
            if chunk.text:
                yield {"type": "text", "content": chunk.text} if tools else chunk.text
            if tools:
                for candidate in chunk.candidates or []:
                    yield from _google_extract_tool_calls(candidate.content.parts)

    def _anthropic_client(self):
        """Create and return an Anthropic SDK client.

        Returns:
            An authenticated ``anthropic.Anthropic`` instance.
        """
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        return client

    def _ollama_client(self, host: Literal["local", "cloud"]):
        """Create and return an Ollama SDK client.

        Args:
            host: Which Ollama deployment to target ("local" or "cloud").

        Returns:
            An authenticated or unauthenticated ``ollama.Client`` instance.

        Raises:
            ValueError: If ``host`` is not "local" or "cloud".
        """
        if host == "cloud" and settings.ollama_api_key is not None:
            client = Client(
                host="https://ollama.com",
                headers={"Authorization": "Bearer " + settings.ollama_api_key},
            )
        elif host == "local":
            client = Client(host="http://localhost:11434")
        else:
            raise ValueError("Host must be either 'local' or 'cloud'")

        return client

    def _openai_client(self):
        """Create and return an OpenAI SDK client.

        Returns:
            An authenticated ``openai.OpenAI`` instance.
        """
        return openai.OpenAI(api_key=settings.openai_api_key)

    def _google_client(self):
        """Create and return a Gemini Developer SDK client.

        Returns:
            An authenticated ``google.genai.Client`` instance.
        """
        client = genai.Client(api_key=settings.gemini_api_key)
        return client
