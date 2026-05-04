PROVIDER_MODELS = {
    "Anthropic": [
        "claude-opus-4-7",
        "claude-sonnet-4-6",
        "claude-haiku-4-5",
    ],
    "OpenAI": [
        "gpt-5.5",
        "gpt-5.4",
        "gpt-5.4-mini",
        "gpt-5.4-nano",
        "gpt-5.3-codex",
    ],
    "Gemini": [
        "gemini-3.1-pro-preview",
        "gemini-3.1-flash-lite",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
    ],

    # ── Ollama Cloud ────────────────────────────────────────────────────────────
    "Ollama Cloud": [
        # Kimi
        "kimi-k2.6",                # No size tag — single cloud model
        "kimi-k2.5",                # No size tag — single cloud model
        "kimi-k2",                  # No size tag — single cloud model
        "kimi-k2-thinking",         # No size tag — single cloud model
        # GLM (Z.ai)
        "glm-5.1",                  # No size tag — single cloud model
        "glm-5",                    # No size tag — 744B total / 40B active
        "glm-4.7",                  # No size tag — single cloud model
        "glm-4.6",                  # No size tag — single cloud model
        # DeepSeek
        "deepseek-v4-pro",          # No size tag — single cloud model
        "deepseek-v4-flash",        # No size tag — 284B total / 13B active
        "deepseek-v3.2",            # No size tag — single cloud model
        "deepseek-v3.1",            # No size tag — 671B
        # Google / Gemma
        "gemma4:26b",               # MoE 26B (4B active) — workstation
        "gemma4:31b-cloud",         # Dense 31B — Ollama hosted
        "gemini-3-flash-preview",   # No size tag — single cloud model
        # Qwen
        "qwen3.5:0.8b",
        "qwen3.5:2b",
        "qwen3.5:4b",
        "qwen3.5:9b",
        "qwen3.5:27b",
        "qwen3.5:35b",
        "qwen3.5:122b",
        "qwen3.6:27b",
        "qwen3.6:35b",
        "qwen3-coder-next",         # No size tag — single cloud model
        "qwen3-coder:30b",
        "qwen3-coder:480b",
        "qwen3-next:80b",
        "qwen3-vl:2b",
        "qwen3-vl:4b",
        "qwen3-vl:8b",
        "qwen3-vl:30b",
        "qwen3-vl:32b",
        "qwen3-vl:235b",
        # Mistral
        "mistral-large-3",          # No size tag — single cloud model
        "mistral-medium-3.5:128b",
        "devstral-2:123b",
        "devstral-small-2:24b",
        "ministral-3:3b",
        "ministral-3:8b",
        "ministral-3:14b",
        # MiniMax
        "minimax-m2.7",             # No size tag — single cloud model
        "minimax-m2.5",             # No size tag — single cloud model
        "minimax-m2.1",             # No size tag — single cloud model
        "minimax-m2",               # No size tag — single cloud model
        # NVIDIA Nemotron
        "nemotron-3-super:120b",
        "nemotron-3-nano:4b",
        "nemotron-3-nano:30b",
        # OpenAI open-weight
        "gpt-oss:20b",
        "gpt-oss:120b",
        # Other
        "cogito-2.1:671b",
    ],

    "Ollama Local": [
        # Google Gemma
        "gemma4:e2b",
        "gemma4:e4b",
        "gemma4:26b",
        "gemma4:31b",
        "gemma3:1b",
        "gemma3:4b",
        "gemma3:12b",
        "gemma3:27b",
        "gemma3n:e2b",
        "gemma3n:e4b",
        "gemma2:2b",
        "gemma2:9b",
        "gemma2:27b",
        # Meta Llama
        "llama3.3:70b",
        "llama3.1:8b",
        "llama3.1:70b",
        "llama3.2:1b",
        "llama3.2:3b",
        "llama3:8b",
        "llama3:70b",
        "llama4:16x17b",            # Scout — MoE, 10M context
        # Qwen
        "qwen3:0.6b",
        "qwen3:1.7b",
        "qwen3:4b",
        "qwen3:8b",
        "qwen3:14b",
        "qwen3:30b",
        "qwen3:32b",
        "qwen3.5:0.8b",
        "qwen3.5:2b",
        "qwen3.5:4b",
        "qwen3.5:9b",
        "qwen3.5:27b",
        "qwen3.5:35b",
        "qwen2.5:0.5b",
        "qwen2.5:1.5b",
        "qwen2.5:3b",
        "qwen2.5:7b",
        "qwen2.5:14b",
        "qwen2.5:32b",
        "qwen2.5:72b",
        "qwen2.5-coder:0.5b",
        "qwen2.5-coder:1.5b",
        "qwen2.5-coder:3b",
        "qwen2.5-coder:7b",
        "qwen2.5-coder:14b",
        "qwen2.5-coder:32b",
        # Mistral
        "mistral:7b",
        "mistral-nemo:12b",
        "mistral-small:22b",
        "mistral-small3.2:24b",
        "mistral-small3.1:24b",
        "magistral:24b",
        "mixtral:8x7b",
        "mixtral:8x22b",
        "codestral:22b",
        "devstral:24b",
        # Microsoft Phi
        "phi4:14b",
        "phi4-reasoning:14b",
        "phi4-mini:3.8b",
        "phi4-mini-reasoning:3.8b",
        "phi3:3.8b",
        "phi3:14b",
        "phi3.5:3.8b",
        # DeepSeek
        "deepseek-r1:1.5b",
        "deepseek-r1:7b",
        "deepseek-r1:8b",
        "deepseek-r1:14b",
        "deepseek-r1:32b",
        "deepseek-r1:70b",
        "deepseek-coder-v2:16b",
        # IBM Granite
        "granite4:350m",
        "granite4:1b",
        "granite4:3b",
        "granite4.1:3b",
        "granite4.1:8b",
        "granite4.1:30b",
        "granite3.3:2b",
        "granite3.3:8b",
        "granite3.2:2b",
        "granite3.2:8b",
        "granite3.1-dense:2b",
        "granite3.1-dense:8b",
        "granite3.1-moe:1b",
        "granite3.1-moe:3b",
        # Cohere Command
        "command-r:35b",
        "command-r7b:7b",
        "command-r-plus:104b",
        "command-a:111b",
        # Reasoning / thinking
        "qwq:32b",
        "exaone-deep:2.4b",
        "exaone-deep:7.8b",
        "exaone-deep:32b",
        "openthinker:7b",
        "openthinker:32b",
        # Coding specialists
        "deepcoder:1.5b",
        "deepcoder:14b",
        "mathstral:7b",
        "qwen3-coder:30b",
        # General / instruction-tuned
        "hermes3:3b",
        "hermes3:8b",
        "hermes3:70b",
        "cogito:3b",
        "cogito:8b",
        "cogito:14b",
        "cogito:32b",
        "cogito:70b",
        "aya-expanse:8b",
        "aya-expanse:32b",
        "dolphin3:8b",
        "olmo2:7b",
        "olmo2:13b",
        "olmo-3:7b",
        "olmo-3:32b",
        "smollm2:135m",
        "smollm2:360m",
        "smollm2:1.7b",
        "granite3-dense:2b",
        "granite3-dense:8b",
        "lfm2:24b",
        "lfm2.5-thinking:1.2b",
    ],
}
