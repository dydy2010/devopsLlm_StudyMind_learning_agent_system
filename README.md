# StudyMind

An AI-powered multi-agent study companion. A user describes a topic they want to learn, sets a deadline, picks a study format, and receives a personalised study plan plus generated summaries, questions, or flashcards — all grounded in the official documentation for that topic.

---

## How it works

StudyMind uses four specialised agents that work together through a central Orchestrator:

```
User (Streamlit chat)
        ↓
  Orchestrator          ← the brain — reads the conversation and decides what to do next
    ├── Analyzer        ← crawls official docs, chunks and embeds them into a vector database
    ├── Scheduler       ← creates a week-by-week study plan based on topic and deadline
    └── Generator       ← retrieves relevant docs and generates study material
```

No third-party agent framework is used (no LangGraph, no CrewAI). The orchestration is plain Python.

---

## Conversation flow

When a user opens the app, the Orchestrator guides them through this sequence:

| Step | User does | System does |
|---|---|---|
| 1 | Names a topic (e.g. "numpy") | Asks for a deadline |
| 2 | Gives a deadline | Analyzer crawls the official docs, then Scheduler creates a plan grounded in that content |
| 3 | Reviews the plan | System asks for approval |
| 4 | Approves the plan | System asks for study format |
| 5 | Picks a format (summaries / questions / flashcards) | Confirms readiness |
| 6 | Asks study questions | Generator answers using the indexed docs |

**Why the Analyzer runs before the Scheduler:**
The Scheduler queries the indexed documentation to ground the study plan in what the docs actually cover. If it ran first, the plan would be based only on the LLM's general knowledge — which may not match the actual content of the docs.

---

## Project structure

```
Group-2/
├── app.py                  — Streamlit chat UI (entry point)
├── orchestrator.py         — routes user input to the right agent via LLM
├── state.py                — shared data structure passed between all agents
├── config.py               — environment variables, LLM client, ChromaDB client
│
├── agents/
│   ├── analyzer.py         — crawls docs, embeds content, stores in ChromaDB
│   ├── scheduler.py        — generates a week-by-week study plan via LLM
│   └── generator.py        — retrieves docs from ChromaDB, generates study material
│
├── utils/
│   ├── chunking.py         — splits markdown pages into ~500-token chunks
│   ├── embeddings.py       — batched embedding calls to nomic-embed-text
│   └── chroma.py           — helpers for creating/accessing ChromaDB collections
│
├── scripts/
│   ├── seed_db.py          — one teammate runs this to crawl docs and export a fixture
│   └── load_fixtures.py    — other teammates run this to load the fixture locally
│
├── data/                   — committed JSON fixtures (pre-chunked docs, no vectors)
├── sessions/               — gitignored — one JSON file per user session
├── tests/
│   └── test_orchestrator.py — smoke test for the orchestrator routing loop
│
├── environment.yml         — conda environment definition
├── .env.example            — template for environment variables
└── .env                    — your local config (gitignored — never commit this)
```

---

## File-by-file explanation

### `app.py`
The entry point. Run with `streamlit run app.py`.

- Renders the chat interface using Streamlit's built-in chat components
- Manages the session ID (stored in the URL so page refreshes resume the same session)
- Loads and saves session state to `sessions/{session_id}.json` after every message
- Calls `orchestrator.run()` for each user message and displays the response
- Handles errors gracefully so a backend failure does not crash the UI

### `orchestrator.py`
The routing brain of the system.

- Receives every user message from `app.py`
- Sends the full conversation history to the LLM with a system prompt that defines four possible actions
- Parses the LLM's JSON response to determine which agent to call
- Updates the shared State before calling the agent (e.g. writes `topic` and `deadline` into State when a schedule action is chosen)
- Returns the agent's response back to `app.py`

The four actions the LLM can return:
```json
{"action": "reply", "message": "..."}           ← plain conversation
{"action": "schedule", "topic": "...", "deadline": "YYYY-MM-DD"}
{"action": "analyze", "topic": "...", "study_type": "..."}
{"action": "generate", "query": "..."}
```

### `state.py`
Defines the shared data structure (`State`) that every agent reads from and writes to.

```python
class State(TypedDict):
    topic: str            # the subject the user wants to learn
    deadline: str         # ISO date — when the user wants to be proficient
    study_type: str       # "summaries" | "questions" | "flashcards"
    plan_approved: bool   # True once the user has approved the study plan
    plan: dict            # the week-by-week study plan from Scheduler
    history: list         # full conversation history
    progress: dict        # completed topics and scores
```

State is serialised to JSON and saved after every turn. Chunks are **never** stored in State — they live in ChromaDB.

### `config.py`
Single source of truth for configuration and shared clients.

- Loads all environment variables from `.env`
- Creates the single `llm` (OpenAI-compatible client) used by every agent
- Creates the single `chroma_client` (ChromaDB) used by every agent
- Configures logging so all agents log in the same format

**To switch LLM provider:** change `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY` in `.env`. No code changes needed anywhere.

---

### `agents/analyzer.py`
Builds the per-topic vector index that powers retrieval.

**Pipeline:**
1. Check if this topic's ChromaDB collection already exists — skip if so
2. Find the docs URL from `KNOWN_DOCS` dict, fall back to DuckDuckGo search
3. Crawl the docs site using Firecrawl (max 50 pages, returns clean markdown)
4. Split each page into chunks using `utils/chunking.py`
5. Embed all chunks in batches using `utils/embeddings.py`
6. Store vectors + text in ChromaDB under a collection named after the topic
7. Export raw chunks (no vectors) to `data/{topic}_chunks.json` for teammates

The crawl only runs once per topic. Subsequent users get results instantly from ChromaDB.

**Extending to new topics:** add an entry to `KNOWN_DOCS` in `analyzer.py`:
```python
KNOWN_DOCS = {
    "numpy": "https://numpy.org/doc/stable/",
    "pytorch": "https://pytorch.org/docs/stable/",
    "pandas": "https://pandas.pydata.org/docs/",
    # add more here
}
```

### `agents/scheduler.py`
Generates a week-by-week study plan grounded in the actual documentation.

- Always runs **after** the Analyzer — ChromaDB must already contain the topic's content
- Queries ChromaDB for high-level overview chunks to understand what the docs cover
- Passes those chunks to the LLM as context alongside the topic, deadline, and progress
- Parses the JSON response into a week-keyed dict and writes it into `state["plan"]`
- Returns a formatted, human-readable plan to the chat for the user to approve

### `agents/generator.py`
Answers study questions using the indexed documentation.

- Embeds the user's query using `nomic-embed-text`
- Queries ChromaDB for the 5 most relevant chunks (using `query_embeddings=`, never `query_texts=`)
- Builds a system prompt that varies by `study_type`:
  - `summaries` → concise summary grounded in the docs
  - `questions` → practice questions with reference answers
  - `flashcards` → Q/A pairs in flashcard format
- Calls the LLM with the retrieved chunks as context

---

### `utils/chunking.py`
One function: `chunk_markdown(text, chunk_size=500, overlap=50)`.

Splits a markdown page into smaller pieces using section-aware separators (`\n## `, `\n### `, `\n\n`, etc.). This keeps H2/H3 section boundaries intact where possible, so each chunk tends to be self-contained on one topic — which improves retrieval quality.

### `utils/embeddings.py`
One function: `embed_batch(texts, batch_size=32)`.

Always use this instead of calling `llm.embeddings.create()` directly. Sending chunks as a list collapses 250 sequential API calls into ~8 batched calls — roughly 10x faster on the same hardware.

### `utils/chroma.py`
Two functions: `get_or_create_collection(topic)` and `collection_exists(topic)`.

All ChromaDB collection access in the project goes through these helpers. They enforce two critical invariants:
1. `embedding_function=None` — so ChromaDB never uses its own embedding model (which would be incompatible with our `nomic-embed-text` vectors)
2. `topic.lower()` — so collection names are always lowercase and consistent

---

### `scripts/seed_db.py`
```bash
python scripts/seed_db.py --topic numpy
```

Run by **one teammate per topic**. Calls the Analyzer to crawl the docs and exports the raw chunks to `data/numpy_chunks.json`. Commit this file so everyone else can skip the crawl.

### `scripts/load_fixtures.py`
```bash
python scripts/load_fixtures.py --topic numpy
```

Run by **every other teammate** who wants to test the Generator locally without running Firecrawl. Reads the committed JSON fixture, re-embeds the chunks locally, and loads them into ChromaDB.

---

## Setup

### 1. Create the conda environment
```bash
# with mamba (faster)
mamba env create -f environment.yml

# or with conda
conda env create -f environment.yml

conda activate studymind
```

### 2. Configure your `.env` file
Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

**Option A — Ollama (local, needs a GPU or fast CPU):**
```
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:14b
LLM_API_KEY=local
EMBED_MODEL=nomic-embed-text
```
Then pull the models:
```bash
ollama pull qwen3:14b
ollama pull nomic-embed-text
```

**Option B — Gemini free tier (recommended if no GPU):**
```
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-2.0-flash
LLM_API_KEY=your-key-from-aistudio.google.com
EMBED_MODEL=nomic-embed-text
```
Get a free API key at [aistudio.google.com](https://aistudio.google.com). Note: embeddings (`nomic-embed-text`) still require Ollama running locally.

**Option C — OpenAI:**
```
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...
EMBED_MODEL=nomic-embed-text
```

### 3. Start Firecrawl (only needed for the Analyzer)
Firecrawl is a self-hosted web crawler that the Analyzer uses to scrape documentation sites. Skip this step if a teammate has already run `seed_db.py` and committed the fixture files.

```bash
# install Docker Desktop first, then:
docker-compose -f firecrawl/docker-compose.yaml up -d
```

### 4. Run the app
```bash
streamlit run app.py
```

---

## Which agent do I work on?

| Agent | File | What to implement |
|---|---|---|
| Analyzer | `agents/analyzer.py` | Firecrawl integration, chunking, embedding, ChromaDB storage |
| Scheduler | `agents/scheduler.py` | LLM prompt refinement, plan parsing, progress tracking |
| Generator | `agents/generator.py` | ChromaDB retrieval tuning, prompt refinement per study_type |
| Orchestrator | `orchestrator.py` | Routing prompt refinement, few-shot examples, edge case handling |

Each agent is a standalone Python function. You can develop and test your agent independently — just import `state.py` for the shared data structure and `config.py` for the LLM and ChromaDB clients.

---

## Running the tests
```bash
pytest tests/
```

The smoke test mocks the LLM so no API key or running Ollama is needed.

---

## Key rules (read before writing code)

1. **Never instantiate `OpenAI()` or `chromadb.PersistentClient()` outside `config.py`** — import `llm` and `chroma_client` from there
2. **Never store chunks in `State`** — ChromaDB is the only chunk store
3. **Never call `collection.query(query_texts=...)`** — always embed the query yourself and pass `query_embeddings=`
4. **Never call `llm.embeddings.create()` per chunk** — always use `utils/embeddings.py`'s `embed_batch()`
5. **Never write to `data/`, `sessions/`, or `chroma_db/` without `os.makedirs(..., exist_ok=True)` first**
6. **Never commit `.env`** — it contains API keys and is gitignored
