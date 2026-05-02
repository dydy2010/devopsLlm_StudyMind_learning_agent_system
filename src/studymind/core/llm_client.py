"""
LLM Client wrapper — SM-003
Owner: Robin Girardin
"""

import anthropic
from google import genai
from google.genai import types
import openai
from studymind.core.config import settings
from studymind.core.exceptions import LLMError, UnsupportedProviderError
from typing import Literal, TypeAlias, Generator
from ollama import Client

Provider: TypeAlias = Literal["openai", "anthropic", "ollama-local", "ollama-cloud", "google"]


def google_build_contents(messages: list[dict[str, str]]) -> list[types.Content]:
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


class StudyMindLLMClient:
    """Unified LLM client wrapper for multiple providers.

    Provides a consistent interface for streaming chat completions across
    Anthropic, OpenAI, Ollama (local & cloud), and Google Gemini.
    """

    def __init__(
        self,
        provider: Provider,
        model_name: str,
        api_key: str,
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

        self.anthropic_client = self._anthropic_client()
        self.openai_client = self._openai_client()
        self.ollama_cloud_client = self._ollama_client(host="cloud")
        self.ollama_local_client = self._ollama_client(host="local")
        self.google_client = self._google_client()

    def chat(self, messages, stream=True) -> Generator[str, None, None]:
        """Route chat messages to the configured provider.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            stream: Whether to stream the response token by token.

        Yields:
            Text chunks from the model response.

        Raises:
            UnsupportedProviderError: If the configured provider is not
                recognised.
        """
        if self.provider == "anthropic":
            yield from self._anthropic_chat(messages, stream=stream)
        elif self.provider == "openai":
            yield from self._openai_chat(messages, stream=stream)
        elif self.provider == "ollama-cloud":
            yield from self._ollama_chat(messages, host="cloud", stream=stream)
        elif self.provider == "ollama-local":
            yield from self._ollama_chat(messages, host="local", stream=stream)
        elif self.provider == "google":
            yield from self._google_chat(messages, stream=stream)
        else:
            raise UnsupportedProviderError()

    def _ollama_chat(
        self,
        messages: list[dict[str, str]],
        host: Literal["local", "cloud"],
        stream: bool = True,
    ) -> Generator[str, None, None]:
        """Stream or fetch a chat completion from an Ollama host.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            host: Which Ollama deployment to target ("local" or "cloud").
            stream: Whether to stream the response.

        Yields:
            Text chunks when streaming, or the full response text otherwise.

        Raises:
            ValueError: If ``host`` is not "local" or "cloud".
        """
        if host == "local":
            response = self.ollama_local_client.chat(self.model, messages=messages, stream=stream)
            if stream:
                for part in response:
                    yield part.message.content
            else:
                yield response.message.content
        elif host == "cloud":
            response = self.ollama_cloud_client.chat(self.model, messages=messages, stream=stream)
            if stream:
                for part in response:
                    yield part.message.content
            else:
                yield response.message.content
        else:
            raise ValueError("Host must be either 'local' or 'cloud'")

    def _anthropic_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        stream: bool = True,
    ) -> Generator[str, None, None]:
        """Stream or fetch a chat completion from Anthropic.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            max_tokens: Maximum number of tokens to generate.
            stream: Whether to stream the response.

        Yields:
            Text chunks when streaming, or the full response text otherwise.
        """
        response = self.anthropic_client.messages.create(
            max_tokens=max_tokens,
            messages=messages,
            model=self.model,
            stream=stream,
        )

        if stream:
            for event in response:
                if event.type == "content_block_delta":
                    yield event.delta.text
        else:
            yield response.content[0].text

    def _openai_chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = True,
    ) -> Generator[str, None, None]:
        """Stream or fetch a chat completion from OpenAI.

        Args:
            messages: A list of message dictionaries with "role" and "content".
            stream: Whether to stream the response.

        Yields:
            Text chunks when streaming, or the full response text otherwise.
        """
        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=stream,
        )

        if stream:
            for chunk in response:
                content = chunk.choices[0].delta.content
                if content is not None:
                    yield content
        else:
            yield response.choices[0].message.content

    def _google_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        stream: bool = True,
    ) -> Generator[str, None, None]:
        """Stream or fetch a chat completion from Google Gemini.

        Args:
            messages: A list of message dictionaries with "role" and "content".
                System messages are extracted and passed as
                ``system_instruction``.
            max_tokens: Maximum number of output tokens.
            stream: Whether to stream the response.

        Yields:
            Text chunks when streaming, or the full response text otherwise.
        """
        system_instruction: str | None = next(
            (m["content"] for m in messages if m["role"] == "system"), None
        )

        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            system_instruction=system_instruction,
        )
        contents = google_build_contents(messages)

        if stream:
            for chunk in self.google_client.models.generate_content_stream(
                model=self.model,
                contents=contents,
                config=config,
            ):
                yield chunk.text
        else:
            response = self.google_client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
            yield response.text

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
            client = Client(host="https://localhost:11434")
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
