# StudyMind

> **Multi-agent AI learning assistant that helps engineers master a technical framework (e.g. PyTorch) before a user-defined deadline.**

StudyMind ingests official framework documentation via a RAG pipeline, generates structured learning roadmaps with Mermaid mind maps, produces MCQs and concept summary cards, and tracks progress through an adaptive scheduler. All agents are coordinated by an Orchestrator and exposed through a Streamlit chat interface.

**Target framework for the current MVP:** PyTorch  
**Sprint length:** 22 days | **Team:** 4

---

## What StudyMind does

1. **Onboarding** — You pick a framework, a target proficiency level (beginner / intermediate / advanced), and a deadline.
2. **Documentation ingestion** — The system downloads / scrapes the official docs, chunks them, embeds them, and stores them in a local vector database (ChromaDB or FAISS).
3. **Roadmap generation** — The Analyzer retrieves relevant docs; the Generator Agent produces a Mermaid mind map and a day-by-day learning plan.
4. **Practice** — The Generator creates multiple-choice questions and concept cards grounded in the docs. The Orchestrator routes chat messages to the right agent.
5. **Tracking** — The Progress Tracker detects weak areas from MCQ results. The Scheduler recommends the next topics to study.

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.11+ |
| Packaging | `setuptools` + `pyproject.toml` (editable install) |
| LLM client | Anthropic Claude (Sonnet), OpenAI optional |
| RAG / embeddings | LangChain, ChromaDB / FAISS |
| Web scraping | `crawl4ai`, `BeautifulSoup4`, `pypdf` |
| Frontend | Streamlit |
| Testing | `pytest` (unit + integration) |
| Lint / format | `ruff`, `mypy`, `pre-commit` |

---

## Prerequisites

- **Python 3.11 or newer**
- **Git**
- **make**
- **(Optional) Conda / Mamba** — strongly recommended for environment isolation
- **(Optional) API keys:**
  - `ANTHROPIC_API_KEY` — required (default LLM)
  - `OPENAI_API_KEY` — optional
  - And any others.

`make` is a simple program that allows to run building, linting or bash command in general, easily.
It is optional to use.
If your wish to use it, you'll need to install it.
Alternatively, you can just run the specified function inside `Makefile` manually.

---

## Quick start

### 1. Clone the repository

```bash
git clone <repo-url> && cd studymind
```

### 2. Create an isolated environment

**Option A — Conda / Mamba (recommended)**

```bash
mamba env create -f environment.yaml
conda activate studymind
```

If you only have `conda`:

```bash
conda env create -f environment.yaml
conda activate studymind
```

If you have `uv`:

```bash
uv sync
```

**Option B — plain pip in a virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\activate            # Windows

pip install -e ".[dev]"
```

> **Tip:** The `-e .[dev]` flag installs the package in *editable* mode plus all development dependencies (pytest, ruff, mypy, pre-commit).

### 3. Install Git hooks (one-time)

`pre-commit` is a python library that runs `ruff` (lint + format) and basic file checks on every commit.

Once installed in your virtual environment, run the following command to setup the commit hooks.

```bash
pre-commit install
```

### 4. Configure secrets

```bash
cp .env.example .env
```

Open `.env` and replace the placeholder values. At minimum you need:

```bash
ANTHROPIC_API_KEY=sk-ant-your-real-key
```

You can tweak other settings (model names, chunk sizes, vector-store backend) — see the `.env.example` comments for descriptions of each variable.

### 5. Build the RAG index (first time only)

```bash
make ingest
```

This downloads / scrapes the PyTorch docs, chunks them, creates embeddings, and persists the index to `data/vectordb`.

> **Note:** This step can take a few minutes and requires an internet connection + working API keys.

### 6. Launch the app

```bash
make run
```

Then open your browser at `http://localhost:8501`.

---

## Makefile reference

| Command | What it does |
|---------|--------------|
| `make install` | Editable install + pre-commit hooks |
| `make ingest` | Run the RAG ingestion pipeline |
| `make run` | Start the Streamlit frontend (`app.py`) |
| `make test` | Fast unit tests (no API keys required) |
| `make test-all` | Unit + integration tests (requires API keys) |
| `make lint` | Run `ruff` linter on `src/` and `tests/` |
| `make format` | Auto-format code with `ruff format` |
| `make typecheck` | Run `mypy` on `src/` |

---

## Testing guide

The test suite is split into two layers so you can iterate quickly without burning API credits.

**Fast unit tests** (no network calls)

```bash
make test
# or explicitly:
pytest tests/unit -v
```

**Full test suite** (integration + E2E — needs API keys)

```bash
make test-all
# or explicitly:
pytest tests/ -v --tb=short
```

Integration tests are marked with `pytest.mark.integration`. You can run only those, or skip them, using pytest markers:

```bash
pytest -m integration                  # only integration
pytest -m "not integration"          # skip integration
```

---

## Project structure

```
studymind/
├── src/studymind/              # Main installable package
│   ├── core/                   # Shared building blocks
│   │   ├── config.py           # Environment / settings loader (Pydantic)
│   │   ├── llm_client.py       # Reusable LLM wrapper (Claude / OpenAI)
│   │   ├── schemas.py          # Pydantic dataclasses for cross-agent messages
│   │   ├── session_state.py    # Lightweight per-session state (JSON serializable)
│   │   └── exceptions.py       # Shared custom exceptions
│   ├── rag/                    # Retrieval-Augmented Generation pipeline
│   │   ├── ingestion.py        # Doc download, chunking, embedding creation
│   │   ├── vector_store.py     # ChromaDB / FAISS abstraction
│   │   ├── retriever.py        # Query → top-k chunks
│   │   └── embeddings.py       # Embedding-model wrapper
│   ├── agents/                 # Multi-agent system
│   │   ├── base.py             # Abstract base class for agents
│   │   ├── analyzer.py         # Doc retrieval + summarisation (RAG consumer)
│   │   ├── generator.py        # Mind maps, concept cards
│   │   ├── orchestrator.py     # Intent routing + session management
│   │   └── scheduler.py        # Adaptive learning plan up to deadline
│   ├── prompts/                # Version-controlled Jinja / raw prompt templates
│   │   ├── analyzer.py
│   │   ├── generator.py
│   │   ├── orchestrator.py
│   │   └── scheduler.py
│   └── frontend/               # Streamlit UI
│       ├── app.py              # Entry point (`streamlit run` target)
│       ├── onboarding.py       # Framework / deadline / level selector
│       ├── chat.py             # Chat interface with agent responses
│       ├── dashboard.py        # Progress dashboard (topics, weak areas, schedule)
│       └── components.py       # Reusable Streamlit widgets
├── tests/
│   ├── unit/                   # Fast, isolated tests for each module
│   ├── integration/            # RAG pipeline + end-to-end happy path
│   └── conftest.py             # Shared pytest fixtures
├── data/
│   ├── raw/                    # Downloaded docs (PDF, HTML)
│   ├── vectordb/               # Persisted embeddings & vector index
│   └── sessions/               # Saved user session JSON files
├── notebooks/                  # Exploration & prototype notebooks
│   ├── 01_rag_exploration.ipynb
│   ├── 02_mindmap_prototyping.ipynb
│   └── 03_orchestrator_sketch.ipynb
├── docs/
│   ├── architecture.md         # Full component diagram & breakdown
│   └── studymind_backlog.md    # Jira-style sprint backlog
├── Makefile                    # Conveniences for install / run / test
├── pyproject.toml              # Package metadata, tool configs (ruff, mypy, pytest)
├── environment.yaml            # Conda / Mamba environment spec
├── requirements.txt            # (optional fallback) direct pip deps
├── requirements-dev.txt        # Dev-only dependencies
└── .pre-commit-config.yaml     # Git hooks (ruff, basic checks)
```

---

## Architecture overview

```mermaid
graph TD
    U([User]) --> FE[Frontend / Streamlit]
    FE --> ORC[Orchestrator Agent]
    ORC --> ANA[Analyzer Agent]
    ANA --> RAG[(RAG Pipeline ChromaDB / FAISS)]
    RAG --> ANA
    ANA --> ORC
    ORC --> GEN[Generator Agent]
    GEN --> ORC
    ORC --> TRK[Progress Tracker]
    TRK --> SCH[Scheduler Agent]
    SCH --> ORC
    ORC --> FE
```

| Component | Responsibility |
|-----------|----------------|
| **Frontend (Streamlit)** | Onboarding, chat UI, dashboard, inline rendering of mind maps & MCQs. |
| **Orchestrator Agent** | Interprets user intent, manages session state, calls the right downstream agent(s), returns unified responses. |
| **Analyzer Agent** | Retrieves and summarises documentation chunks from the RAG pipeline. |
| **Generator Agent** | Produces Mermaid mind maps and concept summary cards. |
| **Scheduler Agent** | Builds an adaptive day-by-day learning plan up to the user's deadline. |
| **RAG Pipeline** | Ingests raw docs, chunks them, embeds them, and indexes them in a local vector store. |
| **Core** | Shared configuration, Pydantic schemas, LLM client wrapper, session state, exceptions. |

For the full interaction diagram and design rationale, see [`docs/architecture.md`](docs/architecture.md).

---

## How to add a new agent (quick guide)

1. Subclass `BaseAgent` in `src/studymind/agents/<your_agent>.py`.
2. Implement the required `run(...)` / `invoke(...)` interface.
3. Add any new prompt templates to `src/studymind/prompts/<your_agent>.py`.
4. Register the agent in `src/studymind/agents/__init__.py`.
5. Wire the orchestrator routing logic in `src/studymind/agents/orchestrator.py`.
6. Write unit tests in `tests/unit/test_<your_agent>.py`.

---

## Team & module ownership

| Name | Primary modules |
|------|-----------------|
| Robin Girardin | `core/`, `frontend/`, `agents/base.py` |
| Andrin Kohler | `rag/`, `agents/analyzer.py` |
| Semrawit Haile | `agents/generator.py` |
| Dongyuan Gao | `agents/orchestrator.py`, `agents/scheduler.py` |

---

## Common issues for Python initiates

| Problem | Likely cause | Fix |
|---------|--------------|-----|
| `ModuleNotFoundError: studymind` | Package not installed in editable mode | Run `pip install -e ".[dev]"` inside the activated environment |
| `ANTHROPIC_API_KEY not set` | `.env` file missing or not loaded | Create `.env` from `.env.example` and ensure it is in the working directory when you run the app |
| `make: command not found` | Make not installed | Use the explicit Python commands shown in the Makefile (e.g. `streamlit run src/studymind/frontend/app.py`) |
| Integration tests fail / hang | Missing or invalid API keys | Check `.env` and run unit tests with `make test` while debugging |
| Pre-commit hooks fail on first push | Large files or formatting issues | Run `make format` and check for files > 5 MB before committing |
