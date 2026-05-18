from __future__ import annotations

import chainlit as cl
from chainlit.input_widget import Select, TextInput

from .provider_models import PROVIDER_MODELS


async def get_chat_settings(provider="ollama-local", model=None):
    """Renders chat settings with model list tailored to the given provider."""
    models = PROVIDER_MODELS[provider]
    initial_model = model if model in models else models[0]
    settings = await cl.ChatSettings(
        [
            Select(
                id="provider",
                label="Provider",
                values=["anthropic", "openai", "google", "ollama-cloud", "ollama-local"],
                initial_value=provider,
            ),
            Select(
                id="model",
                label="Model",
                values=models,
                initial_value=initial_model,
            ),
            TextInput(
                id="api_key",
                label="API Key",
                description="If needed, the API Key of your chosen provider (treated as password).",
            ),
        ]
    ).send()
    return settings
