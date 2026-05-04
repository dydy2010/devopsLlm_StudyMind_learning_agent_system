import chainlit as cl
from chainlit.input_widget import Select, TextInput
from .provider_models import PROVIDER_MODELS


async def chat_settings(provider="Ollama Local"):
    """Renders chat settings with model list tailored to the given provider."""
    models = PROVIDER_MODELS[provider]
    settings = await cl.ChatSettings(
        [
            Select(
                id="provider",
                label=f"{provider}",
                values=[
                    "Anthropic",
                    "OpenAI",
                    "Gemini",
                    "Ollama Cloud",
                    "Ollama Local"
                ],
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
