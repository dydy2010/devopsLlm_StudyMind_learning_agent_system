"""
LLM Client wrapper — SM-003
Owner: Robin Girardin

Single entry point for all LLM calls. Wraps the Anthropic SDK with basic
retry logic and structured error handling. All agents call `llm_call()`
from here; none instantiate anthropic.Anthropic() themselves.
"""

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from studymind.core.config import settings
from studymind.core.exceptions import LLMError

_client = anthropic.Anthropic(api_key=settings.anthropic_api_key)


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def llm_call(
    prompt: str,
    *,
    system: str = "",
    model: str | None = None,
    max_tokens: int = 2048,
    temperature: float = 0.3,
) -> str:
    """
    Make a single-turn LLM call and return the text response.

    Args:
        prompt: The user message.
        system: Optional system prompt.
        model: Override the default model from settings.
        max_tokens: Maximum tokens in the response.
        temperature: Sampling temperature.

    Returns:
        The assistant's text response as a plain string.

    Raises:
        LLMError: On API failure after retries.
    """
    try:
        messages = [{"role": "user", "content": prompt}]
        kwargs: dict = {
            "model": model or settings.llm_model,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system

        response = _client.messages.create(**kwargs)
        return response.content[0].text
    except anthropic.APIError as exc:
        raise LLMError(f"Anthropic API error: {exc}") from exc
