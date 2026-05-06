"""Runtime configuration and shared client singletons.

Loads environment variables from .env and instantiates the two long-lived clients
(LLM and ChromaDB) exactly once. Every agent imports `llm` and `chroma_client`
from this module — never instantiates its own.

Provider switching:
    Change LLM_BASE_URL, LLM_MODEL, and LLM_API_KEY in .env. No code changes.
    The `openai` Python package speaks to any OpenAI-compatible HTTP endpoint
    (Ollama, OpenAI, Together, Groq, Mistral, etc.).

Embeddings use the same client — Ollama exposes nomic-embed-text via the same
OpenAI-compatible /v1/embeddings endpoint, so we don't need a second client.
"""

import logging
import os
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# ─── LLM ──────────────────────────────────────────────────────────────────────
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen3:30b")
LLM_API_KEY: str = os.getenv("LLM_API_KEY", "local")
EMBED_MODEL: str = os.getenv("EMBED_MODEL", "nomic-embed-text")

# ─── Storage ──────────────────────────────────────────────────────────────────
CHROMA_PATH: str = os.getenv("CHROMA_PATH", "./chroma_db")
SESSIONS_DIR: Path = Path("sessions")
DATA_DIR: Path = Path("data")

# ─── Firecrawl (self-hosted) ──────────────────────────────────────────────────
FIRECRAWL_API_URL: str = os.getenv("FIRECRAWL_API_URL", "http://localhost:3002")
FIRECRAWL_API_KEY: str = os.getenv("FIRECRAWL_API_KEY", "local")

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

# ─── Shared singletons ────────────────────────────────────────────────────────
# These are the ONLY instances of OpenAI() and chromadb.PersistentClient() in
# the archived legacy application. Keep this file self-contained so the backup
# does not depend on the canonical runtime configuration.
llm: OpenAI = OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)