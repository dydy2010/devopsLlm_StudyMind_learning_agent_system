# StudyMind — Codebase Guide

## What this project is
AI-powered multi-agent study companion. A user chats with an Orchestrator agent, specifies a topic they want to learn, sets a deadline, picks a study type, and receives a generated study plan plus summaries/questions based on the official documentation for that topic.

## Architecture — 4 agents, manual orchestration

```
User (Streamlit chat)
        ↓
  Orchestrator          ← routes based on conversation state
    ├── Analyzer        ← finds docs URL → crawls → chunks → embeds → ChromaDB
    ├── Scheduler       ← generates a week-by-week study plan, tracks progress
    └── Generator       ← queries ChromaDB → generates summaries/questions via LLM
```

No agent framework (no LangGraph, no CrewAI). Orchestration is a manual Python loop. Agents are plain functions.

## Tech stack decisions
| Concern | Choice | Reason |
|---|---|---|
| UI | Streamlit | Native chat components, pure Python, fast to build |
| LLM | Ollama (local) default, OpenAI-compatible fallback | Single `openai` Python client works with both — switch via `.env` only |
| LLM model | qwen3:30b (default) | Good instruction following, fits local hardware |
| Embeddings | nomic-embed-text via Ollama | Better quality than sentence-transformers, keeps everything in one tool |
| Orchestration | Manual Python loop | Simple enough for 4 agents, easier to debug than a framework |
| Vector store | ChromaDB | Simple setup, no external service needed |
| Web crawling | Firecrawl (self-hosted) | Handles JS-rendered pages, returns clean markdown, no per-request cost |
| URL discovery | KNOWN_DOCS map + DuckDuckGo fallback | Reliable for known topics, extensible for unknown ones |
| Env management | conda / mamba | Cross-platform, handles non-Python deps |

## Shared state schema
Every agent reads from and writes to a single state dict per session:

```python
class State(TypedDict):
    topic: str            # e.g. "numpy" — extracted by Orchestrator from user input
    deadline: str         # ISO date string — set by Orchestrator from user input
    study_type: str       # "summaries" | "questions" | "flashcards"
    plan: dict            # week-by-week plan — filled by Scheduler
    history: list[dict]   # full conversation history [{"role": ..., "content": ...}]
    progress: dict        # completed topics, scores — updated by Scheduler/Tracker
```

Chunks are never stored in state — the Analyzer writes them to ChromaDB permanently and the Generator queries ChromaDB directly at call time.

In Streamlit, state lives in `st.session_state`.

## Orchestrator routing
The Orchestrator calls the LLM with a system prompt that instructs it to return a JSON action:

```json
{"action": "analyze", "topic": "numpy"}
{"action": "schedule", "topic": "numpy", "deadline": "2026-06-01"}
{"action": "generate", "query": "what is a numpy array?"}
{"action": "reply", "message": "..."}
```

The Orchestrator parses this JSON and calls the appropriate agent function.

## Analyzer pipeline
Triggered mid-conversation once the Orchestrator has extracted the topic. Runs once per topic — results persist in ChromaDB so subsequent users skip the crawl.

```
1. Check ChromaDB — if topic collection exists, skip to done
2. URL discovery — look up KNOWN_DOCS map, fall back to DuckDuckGo search
3. Firecrawl — crawl the docs site (max 50 pages), returns clean markdown per page
4. Chunk — split markdown into ~500 token chunks
5. Embed — nomic-embed-text via Ollama converts each chunk to a vector
6. Store — ChromaDB stores vectors + raw text in a collection named after the topic
```

Known docs map (extend as needed):
```python
KNOWN_DOCS = {
    "numpy": "https://numpy.org/doc/stable/",
    "pytorch": "https://pytorch.org/docs/stable/",
    "pandas": "https://pandas.pydata.org/docs/",
}
```

## Project structure
```
studymind/
├── app.py                      # Streamlit entry point + chat UI
├── orchestrator.py             # main routing loop
├── state.py                    # State TypedDict definition
├── config.py                   # Ollama URL, model names, ChromaDB path, Firecrawl URL
├── agents/
│   ├── __init__.py
│   ├── analyzer.py             # URL discovery → Firecrawl → chunk → embed → ChromaDB
│   ├── scheduler.py            # study plan generation + progress tracking
│   └── generator.py            # ChromaDB retrieval + LLM generation
├── scripts/
│   ├── seed_db.py              # run Analyzer + export chunks to data/{topic}_chunks.json
│   └── load_fixtures.py        # load data/{topic}_chunks.json into local ChromaDB
├── data/
│   └── numpy_chunks.json       # committed pre-chunked fixture (no vectors)
├── sessions/                   # gitignored — one JSON file per user session
├── environment.yml
├── .env.example
└── tests/
    └── test_orchestrator.py
```

## Running locally
```bash
# 1. Install Python dependencies
mamba env create -f environment.yml
conda activate studymind

# 2. Start Ollama and pull required models
ollama pull qwen3:30b        # LLM
ollama pull nomic-embed-text  # embeddings
ollama serve

# 3. Start Firecrawl (self-hosted)
# see https://github.com/mendableai/firecrawl for docker-compose setup
docker-compose -f firecrawl/docker-compose.yaml up -d

# 4. Run the app
streamlit run app.py
```

## LLM client — defined once in config.py
A single shared `openai.OpenAI` client is instantiated in `config.py` and imported by every agent. Switching providers requires only `.env` changes — no code changes anywhere else.

```python
# config.py
from openai import OpenAI
from dotenv import load_dotenv
import os

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL    = os.getenv("LLM_MODEL", "qwen3:30b")
EMBED_MODEL  = os.getenv("EMBED_MODEL", "nomic-embed-text")

llm = OpenAI(base_url=LLM_BASE_URL, api_key=os.getenv("LLM_API_KEY", "local"))
```

Every agent imports:
```python
from config import llm, LLM_MODEL
response = llm.chat.completions.create(model=LLM_MODEL, messages=[...])
```

**Switching to OpenAI cloud — change `.env` only:**
```
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...
```

## Environment variables (.env)
```
# LLM (default: Ollama local)
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:30b
LLM_API_KEY=local
EMBED_MODEL=nomic-embed-text

# Vector store
CHROMA_PATH=./chroma_db

# Firecrawl (self-hosted)
FIRECRAWL_API_URL=http://localhost:3002
FIRECRAWL_API_KEY=local
```

## Session persistence
State is saved to a JSON file per session so users can return and continue where they left off. The file is written after every agent action and loaded on app startup.

```
sessions/
└── {session_id}.json    # serialized State dict
```

## Sharing the vector database between teammates
`chroma_db/` is gitignored. Instead, the Analyzer exports raw text chunks to a committed JSON fixture file after crawling. Teammates load this fixture locally to build their ChromaDB without needing to run Firecrawl or access the internet.

**Fixture format** (`data/{topic}_chunks.json`):
```json
[
  {
    "topic": "numpy",
    "source_url": "https://numpy.org/doc/stable/...",
    "chunk_id": "numpy_001",
    "text": "raw chunk text..."
  }
]
```

No vectors are stored in the JSON — they are always re-generated locally by `nomic-embed-text`. File size is ~10MB per topic, safe to commit.

**Workflow:**
```bash
# Teammate A (runs Analyzer, exports fixture)
python scripts/seed_db.py --topic numpy

# Teammate B (loads fixture into local ChromaDB, skips crawl)
python scripts/load_fixtures.py --topic numpy
```
