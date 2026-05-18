from __future__ import annotations

import chainlit as cl
from chainlit.input_widget import Select, TextInput

from .provider_models import PROVIDER_MODELS


async def get_chat_settings(provider="ollama-local"):
    """Renders chat settings with model list tailored to the given provider."""
    models = PROVIDER_MODELS[provider]
    settings = await cl.ChatSettings(
        [
            Select(
                id="provider",
                label=f"{provider}",
                values=["anthropic", "openai", "gemini", "ollama-cloud", "ollama-local"],
                initial_value=provider,
            ),
            Select(
                id="model",
                label=f"{provider}",
                values=models,
                initial_value=models[0],
            ),
            TextInput(
                id="api_key",
                label="API Key",
                description="If needed, the API Key of your chosen provider (treated as password).",
            ),
        ]
    ).send()
    return settings
