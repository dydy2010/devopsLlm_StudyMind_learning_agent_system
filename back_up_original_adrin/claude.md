# StudyMind — Codebase Guide

## What this project is
AI-powered multi-agent study companion. A user chats with an Orchestrator agent, specifies a topic they want to learn, sets a deadline, picks a study type, and receives a generated study plan plus summaries/questions based on the official documentation for that topic.

## Architecture — 4 agents, manual orchestration

```
User (Streamlit chat)
        ↓
  Orchestrator          ← routes based on conversation state
    ├── Analyzer        ← finds docs URL → Firecrawl crawl → chunk → embed → ChromaDB
    ├── Scheduler       ← generates a week-by-week study plan, tracks progress
    └── Generator       ← embeds query → queries ChromaDB → generates content via LLM
```

No agent framework (no LangGraph, no CrewAI). Orchestration is a manual Python loop. Agents are plain functions.

## Tech stack decisions
| Concern | Choice | Reason |
|---|---|---|
| UI | Streamlit | Native chat components, pure Python, fast to build |
| LLM | Ollama (local) default, any OpenAI-compatible provider via `.env` | Single `openai` Python client works with all — switch via `.env` only |
| LLM model | `qwen3:14b` (Ollama) or `gemini-2.0-flash` (Gemini free tier) | Configure in `.env` |
| Embeddings | `nomic-embed-text` via Ollama | Better quality than sentence-transformers, keeps everything in one tool |
| Orchestration | Manual Python loop | Simple enough for 4 agents, easier to debug than a framework |
| Vector store | ChromaDB | Simple setup, no external service needed |
| Web crawling | Firecrawl (self-hosted) | Handles JS-rendered pages, returns clean markdown, no per-request cost |
| URL discovery | KNOWN_DOCS map + DuckDuckGo fallback | Reliable for known topics, extensible for unknown ones |
| Chunking | `langchain-text-splitters` `RecursiveCharacterTextSplitter` | Markdown-aware section boundaries |
| Env management | conda / mamba | Cross-platform, handles non-Python deps |

## Shared state schema
Every agent reads from and writes to a single state dict per session:

```python
class ChatMessage(TypedDict):
    role: Literal["user", "assistant", "system"]
    content: str

class State(TypedDict):
    topic: str            # set by Orchestrator from "schedule" or "analyze" action
    deadline: str         # ISO date string — set by Orchestrator from "schedule" action
    study_type: str       # "summaries" | "questions" | "flashcards" — set after user picks
    plan_approved: bool   # flipped to True by Orchestrator on "analyze" action
    plan: dict            # week-by-week plan — filled by Scheduler
    history: list[ChatMessage]  # full conversation history, appended by Orchestrator
    progress: dict        # completed topics, scores — updated by Scheduler/Tracker
```

Chunks are **never** stored in State — the Analyzer writes them to ChromaDB permanently and the Generator queries ChromaDB directly at call time using `query_embeddings=` (never `query_texts=`).

## Orchestrator routing
The Orchestrator calls the LLM with a system prompt instructing it to return one JSON action. It then updates State and routes to the correct agent **before** calling it.

```json
{"action": "reply", "message": "..."}
{"action": "analyze", "topic": "numpy", "deadline": "2026-06-01"}
{"action": "set_study_type", "study_type": "summaries"}
{"action": "generate", "query": "what is a numpy array?"}
```

**Important:** `analyze` chains directly into `schedule` inside `_route()`. The Scheduler runs immediately after the Analyzer so it can query ChromaDB for real doc content before creating the plan.

## Conversation flow
```
User names topic           → reply (ask for deadline)
User gives deadline        → analyze (Analyzer crawls docs → Scheduler creates grounded plan)
Plan presented             → reply (ask for approval)
User approves              → reply (ask for study_type)
User picks study_type      → set_study_type (store choice, signal readiness)
User asks question         → generate (Generator answers)
```

## Why Analyzer runs before Scheduler
The Scheduler queries ChromaDB for high-level overview chunks and passes them to the LLM as context. This grounds the study plan in what the docs **actually cover**, not just what the LLM generally knows about the topic. Without this, the plan may include topics absent from the docs or miss important sections.

## Analyzer pipeline
Triggered when both topic and deadline are known. Runs once per topic — results persist in ChromaDB.

```
1. Check ChromaDB — if topic collection exists, return early
2. URL discovery — look up KNOWN_DOCS map, fall back to DuckDuckGo search
3. Firecrawl — crawl the docs site (max 50 pages), returns clean markdown per page
4. Chunk — RecursiveCharacterTextSplitter with markdown-aware separators (~500 tokens)
5. Embed — nomic-embed-text via Ollama in batches (never per-chunk)
6. Store — ChromaDB with embedding_function=None (explicit embeddings always)
7. Export — data/{topic}_chunks.json for teammate fixture sharing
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
Group-2/
├── app.py                      # Streamlit entry point + chat UI
├── orchestrator.py             # main routing loop + LLM-based action router
├── state.py                    # State + ChatMessage TypedDicts, empty_state()
├── config.py                   # env loading, llm + chroma_client singletons, logging
├── agents/
│   ├── __init__.py
│   ├── analyzer.py             # URL discovery → Firecrawl → chunk → embed → ChromaDB
│   ├── scheduler.py            # LLM study plan generation
│   └── generator.py            # ChromaDB retrieval + LLM generation
├── utils/
│   ├── __init__.py
│   ├── chunking.py             # chunk_markdown() with markdown-aware separators
│   ├── embeddings.py           # embed_batch() — batched calls, never per-chunk
│   └── chroma.py               # get_or_create_collection(), collection_exists()
├── scripts/
│   ├── seed_db.py              # run Analyzer + export data/{topic}_chunks.json
│   └── load_fixtures.py        # load fixture into local ChromaDB without Firecrawl
├── data/                       # committed fixtures (no vectors)
├── sessions/                   # gitignored — one JSON file per user session
├── tests/
│   └── test_orchestrator.py
├── environment.yml
├── .env.example
└── .env                        # gitignored — each teammate has their own
```

## Running locally

```bash
# 1. Create and activate the environment
mamba env create -f environment.yml   # or: conda env create -f environment.yml
conda activate studymind

# 2a. Local LLM via Ollama
ollama pull qwen3:14b
ollama pull nomic-embed-text
# Ollama runs as a background service on Windows — no need to run ollama serve manually

# 2b. OR use Gemini free tier (no GPU needed)
# Set LLM_BASE_URL, LLM_MODEL, LLM_API_KEY in .env (see below)

# 3. Start Firecrawl (only needed when Analyzer runs)
# see https://github.com/mendableai/firecrawl for docker-compose setup
docker-compose -f firecrawl/docker-compose.yaml up -d

# 4. Run the app
streamlit run app.py
```

## LLM client — defined once in config.py
A single `openai.OpenAI` client (`llm`) and a single `chromadb.PersistentClient` (`chroma_client`) are instantiated in `config.py` and imported by every agent. Never instantiate these elsewhere.

**Switching providers — change `.env` only, zero code changes:**
```bash
# Ollama local
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:14b
LLM_API_KEY=local

# Gemini free tier
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-2.0-flash
LLM_API_KEY=your-google-api-key

# OpenAI
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...
```

## ChromaDB invariants
- All collection access goes through `utils/chroma.py` helpers
- Collections always created with `embedding_function=None`
- Always pass `embeddings=` to `collection.add()` — never omit it
- Always pass `query_embeddings=` to `collection.query()` — never use `query_texts=`
- Collection name = `topic.lower()`

## Session persistence
State is saved to `sessions/{session_id}.json` after every turn. Session ID is stored in the URL via `st.query_params["sid"]` so page refreshes resume the same session.

## Sharing the vector database between teammates
`chroma_db/` is gitignored. The Analyzer exports raw text chunks (no vectors) to `data/{topic}_chunks.json` after crawling. Teammates embed locally and load into their own ChromaDB.

```bash
# Teammate A — runs Analyzer, commits the fixture
python scripts/seed_db.py --topic numpy

# Teammate B — skips crawl, loads fixture locally
python scripts/load_fixtures.py --topic numpy
```
