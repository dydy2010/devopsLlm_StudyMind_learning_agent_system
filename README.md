# StudyMind

> **Multi-agent AI learning assistant that helps engineers master a technical framework (e.g. PyTorch) before a user-defined deadline.**

StudyMind ingests official framework documentation via a RAG pipeline, generates structured learning roadmaps with Mermaid mind maps, produces MCQs and concept summary cards, and tracks progress through an adaptive scheduler. All agents are coordinated by an Orchestrator and exposed through a Chainlit chat interface.

**Target framework for the current MVP:** PyTorch
**Sprint length:** 22 days | **Team:** 4

---

## What StudyMind does

1. **Onboarding** — You pick a framework, a target proficiency level (beginner / intermediate / advanced), and a deadline.
2. **Documentation ingestion** — The system downloads / scrapes the official docs, chunks them, embeds them, and stores them in a local vector database (ChromaDB or FAISS).
3. **Roadmap generation** — The Analyzer retrieves relevant docs and summarises them; the Generator Agent produces a Mermaid mind map for the topic; the Scheduler Agent builds the day-by-day learning plan up to your deadline.
4. **Practice** — The Generator creates multiple-choice questions and concept cards grounded in the docs. The Orchestrator routes chat messages to the right agent.
5. **Tracking** — The Progress Tracker detects weak areas from MCQ results. The Scheduler recommends the next topics to study.

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.11+ |
| Packaging | `hatchling` + `pyproject.toml` (editable install) |
| LLM client | Anthropic Claude, OpenAI, Google Gemini, Ollama (local + cloud) |
| RAG / embeddings | LangChain, ChromaDB / FAISS |
| Web scraping | `crawl4ai`, `BeautifulSoup4`, `pypdf` |
| Frontend | Chainlit |
| Testing | `pytest` (unit + integration) |
| Lint / format | `ruff`, `mypy`, `pre-commit` |

---

## Prerequisites

StudyMind is an agentic workflow that can run against several LLM providers (Anthropic, OpenAI, Google, or Ollama). You only need a working LLM endpoint of **one** of them — see [LLM setup — pick one of three paths](#llm-setup--pick-one-of-three-paths) below.

- **Python 3.11 or newer**
- **Git**
- **(Optional) `make`** — convenience targets for install / run / test. Without it, just run the commands inside `Makefile` directly.
- **(Optional) Conda / Mamba / `uv`** — strongly recommended for environment isolation.
- **An LLM endpoint** — exactly one of:
  - A cloud API key (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, or `GEMINI_API_KEY`), **or**
  - Ollama installed locally on your machine, **or**
  - SSH access to a remote machine running Ollama on your LAN.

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
make install
```

> **Don't have conda or mamba?** Install Miniforge (includes both):
>
> | OS | Command |
> |---|---|
> | **macOS** (Homebrew) | `brew install --cask miniforge` |
> | **Windows** | Download `.exe` from [GitHub releases](https://github.com/conda-forge/miniforge/releases) and run it |
> | **Linux** | `wget https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh && bash Miniforge3-Linux-x86_64.sh` |
>
> Then close and reopen your terminal.
>
> **If `conda activate` says "Run 'conda init' first":**
>
> | Shell | Command |
> |---|---|
> | macOS / Linux (`zsh`) | `conda init zsh && source ~/.zshrc` |
> | Linux (`bash`) | `conda init bash && source ~/.bashrc` |
> | Windows (cmd) | `conda init cmd.exe` — then restart terminal |
> | Windows (PowerShell) | `conda init powershell` — then restart terminal |

If you only have `conda`:

```bash
conda env create -f environment.yaml
conda activate studymind
make install
```

If you have `uv`:

```bash
uv sync
make install
```

**Option B — plain pip in a virtual environment** (pick the activate line for your OS):

```bash
python -m venv .venv
```

```bash
# Linux / macOS
source .venv/bin/activate
```

```bat
REM Windows (cmd.exe)
.venv\Scripts\activate
```

Then install the package in editable mode:

```bash
pip install -e ".[dev]"
```

> **Tip:** The `-e ".[dev]"` flag installs the package in *editable* mode plus all development dependencies (pytest, ruff, mypy, pre-commit). All runtime deps (LangChain, ChromaDB, sentence-transformers, crawl4ai, ...) are listed in `pyproject.toml` and install in the same step.

> **One-time extra step:** the web crawler used during ingestion needs Chromium. Run this once after installing:
>
> ```bash
> crawl4ai-setup
> ```
>
> `make install` does this for you automatically.

> **If `make ingest` reports `ModuleNotFoundError` for a `langchain_*`, `crawl4ai`, or `html2text` package:** your venv was created from an older `pyproject.toml` before the team added these. Re-run `pip install -e ".[dev]"` inside the activated environment to pick up the new entries.

### 3. Install Git hooks (one-time)

`pre-commit` is a python library that runs `ruff` (lint + format) and basic file checks on every commit.

> **Skip this step if you ran `make install`** — the Makefile target already runs `pre-commit install` for you.

Otherwise:

```bash
pre-commit install
```

### 4. Configure your LLM endpoint

```bash
cp .env.example .env
```

> **⚠️ You MUST edit `.env` after copying.** It contains placeholder defaults. Pick **exactly one** of the three paths below and update the file.

**Path A — Cloud API (easiest, ~2 min, needs API key)**

```bash
# .env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-20250514
ANTHROPIC_API_KEY=sk-ant-your-real-key-here
```

**Path B — Local Ollama (free, runs on your laptop)**

```bash
# .env
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3:8b
```

> Install Ollama first: `curl -fsSL https://ollama.com/install.sh | sh`, then `ollama pull qwen3:8b`.

**Path C — Remote Ollama (team GPU box via SSH tunnel)**

```bash
# .env
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3.6:27b
```

> See [Remote inference server](#path-c--remote-inference-server) below for the one-time SSH tunnel setup.

Other settings (chunk sizes, retriever top-k, vector-store backend) have sensible defaults — see `.env.example` for descriptions.

### 5. Build the RAG index (first time only)

```bash
make ingest
```

This downloads / scrapes the PyTorch docs, chunks them, creates embeddings, and persists the index to `data/vectordb/`.

> **Note:** This step takes a few minutes and requires an internet connection (the embedding model is downloaded from HuggingFace the first time). No LLM API key is needed for this step.
>
> **Apple Silicon Macs:** The very first import of compiled libraries (`numpy`/`scipy`) can take 30–60 s with no visible output — **do not interrupt it**, the process is not frozen.

### 6. Launch the app

```bash
make run
# equivalent to: chainlit run app.py -w     (-w = auto-reload)
```

Then open your browser at `http://localhost:8000` (the URL is also printed in the terminal).

> **The settings panel** is pre-configured from your `.env` file — no need to change anything unless you want to switch providers or models mid-session.

---

## Daily workflow — rerunning after the first install

Once you have completed the Quick start once, you do **not** need to repeat the install or ingestion steps. To start working again after closing your IDE / terminal:

**All paths — always start with:**

```bash
cd Group-2                  # the Makefile and app.py live here
conda activate studymind    # or: source .venv/bin/activate
```

Without an active environment, `chainlit`, `studymind`, and all dependencies are not on `$PATH`.

> **First time in a fresh shell?** If `conda activate` errors with `Run 'conda init' before 'conda activate'`, run this **once per machine**:
>
> ```bash
> conda init zsh && source ~/.zshrc      # macOS / Linux zsh
> # conda init bash && source ~/.bashrc  # Linux bash
> ```
>
> After that, `conda activate studymind` works in every future terminal. If `conda: command not found`, conda itself isn't on `$PATH` — source it once via `source ~/miniforge3/etc/profile.d/conda.sh` (adjust path to your Miniforge / Miniconda install) and then re-run the `conda init` line above.

**Path A — Cloud API**

```bash
make run
```

**Path B — Local Ollama**

Make sure Ollama is running (menu-bar app on macOS, or `ollama serve &` in a spare terminal), then:

```bash
make run
```

**Path C — Remote Ollama (SSH tunnel)** — needs two terminals on your laptop:

```bash
# Terminal 1 — open the tunnel, leave running
ssh -N -L 11434:localhost:11434 <user>@<remote-host>

# Terminal 2 — activate env and launch the app
conda activate studymind
make run
```

Then open `http://localhost:8000`. Re-run `make ingest` only if you change the source docs or chunking settings.

---

## LLM setup — pick one of three paths

The project doesn't care **where** the LLM runs, only that something speaks the right protocol. Three setup paths, ordered from easiest to most involved:

| Path | Best for | Cost | Speed |
|---|---|---|---|
| **A. Cloud API** | Quick start, demos, no GPU needed | Pay per token | Fast |
| **B. Local Ollama** | Free local development, offline work | Free | Limited by your laptop |
| **C. Remote inference server** | Bigger models, team's shared GPU box | Free if box exists | Fast on LAN |

All three plug into the same code. You only change `.env`.

### How the wiring works (same for all paths)

| File | Role |
|---|---|
| `src/studymind/core/config.py` | Reads `.env` and exposes `settings.llm_provider` / `settings.llm_model` (via `pydantic-settings`) |
| `src/studymind/core/llm_client.py` | `StudyMindLLMClient` builds the right SDK client based on `settings` |

```
.env  ──read by──► config.Settings ──used by──► StudyMindLLMClient ──► Anthropic / OpenAI / Gemini / Ollama SDK
```

Five accepted values for `LLM_PROVIDER`:

| `LLM_PROVIDER` | Talks to | Needs API key? |
|---|---|---|
| `anthropic` | Claude (cloud) | `ANTHROPIC_API_KEY` |
| `openai` | OpenAI (cloud) | `OPENAI_API_KEY` |
| `google` | Gemini (cloud) | `GEMINI_API_KEY` |
| `ollama-local` | Ollama on `localhost:11434` | No |
| `ollama-cloud` | ollama.com hosted models | `OLLAMA_API_KEY` |

---

### Path A — Cloud API (easiest, ~2 minutes)

You don't run any model yourself. Hand the project an API key; it calls the provider over the internet.

**Step 1.** Get an API key from one of:

- Anthropic: https://console.anthropic.com/
- OpenAI: https://platform.openai.com/api-keys
- Google AI Studio: https://aistudio.google.com/

**Step 2.** Configure `.env` (pick **one** provider):

```bash
# Anthropic Claude (recommended default)
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-20250514
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

```bash
# OpenAI
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-your-key-here
```

```bash
# Google Gemini
LLM_PROVIDER=google
LLM_MODEL=gemini-2.5-flash-lite
GEMINI_API_KEY=your-key-here
```

**Step 3.** `make ingest && make run`.

**Pros:** zero local setup, fastest for demos.
**Cons:** costs money per call, requires internet.

---

### Path B — Local Ollama on your own computer (free, ~15 minutes)

You run the model on your own laptop. Best when you're iterating offline or don't want to pay per token.

**Step 1.** Install Ollama (Mac / Linux):

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

On Windows, download the installer from https://ollama.com/download.

**Step 2.** Pull a model that fits your laptop:

```bash
ollama pull qwen3:8b
```

`qwen3:8b` is the recommended Mac-friendly default — about 5 GB on disk, runs on 16 GB RAM. For older machines, try `llama3.2:3b`.

**Step 3.** Verify Ollama is running:

```bash
ollama run qwen3:8b
# Type "hello" — if it replies, type /bye to exit.
```

Ollama listens on `http://localhost:11434` automatically in the background.

**Step 4.** Configure `.env`:

```bash
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3:8b
```

No API key needed.

**Step 5.** `make ingest && make run`.

**Pros:** free, works offline, your data stays on your machine.
**Cons:** slower than cloud for big prompts; model size limited by your RAM/VRAM.

---

### Path C — Remote inference server (bigger models, no cloud bill)

A more powerful machine on your LAN — typically a GPU workstation — runs Ollama. Your laptop talks to it over an SSH tunnel. The team-specific deployment notes for our GPU box live in [`DGX_OLLAMA_SETUP_PLAN.md`](DGX_OLLAMA_SETUP_PLAN.md); the section below is the **generic** version anyone can reuse.

This setup needs **two machines**: the *server* (the powerful one) and the *client* (your laptop).

#### Why this works without changing the code

The Ollama client in `src/studymind/core/llm_client.py:485` is hardcoded to `http://localhost:11434`. We use an **SSH tunnel** so that "localhost on the laptop" actually means "the remote server's port 11434". The code thinks it's local; the inference happens remotely.

```
┌──────────────────┐       SSH tunnel        ┌──────────────────┐
│   Your laptop    │ ──────────────────────► │  Remote server   │
│ localhost:11434  │ ── forwards traffic ──► │  Ollama :11434   │
│ (the code talks  │                          │  (real model)    │
│  to this)        │                          │                  │
└──────────────────┘                          └──────────────────┘
```

#### Phase 1 — On the remote server (one-time setup)

```bash
ssh <user>@<remote-host>
curl -fsSL https://ollama.com/install.sh | sh        # install Ollama
ollama pull qwen3.6:27b                              # or whatever fits the box

# start Ollama bound to all interfaces (default 127.0.0.1 would block remote calls)
OLLAMA_HOST=0.0.0.0:11434 \
OLLAMA_NUM_PARALLEL=2 \
OLLAMA_KEEP_ALIVE=6m \
ollama serve
```

Leave that terminal running (or wrap in `tmux` / `systemd` for a persistent setup). Verify in a second SSH session:

```bash
curl http://localhost:11434/api/version
# {"version":"0.x.y"}
```

#### Phase 2 — On your laptop (every time you want to use the server)

```bash
# Open the SSH tunnel — leave this running
ssh -N -L 11434:localhost:11434 <user>@<remote-host>
```

What the flags do:

- `-L 11434:localhost:11434` — forward laptop's port 11434 to the server's port 11434.
- `-N` — don't open a shell, just keep the tunnel alive.

Verify the tunnel in another terminal:

```bash
curl http://localhost:11434/api/version
# Same {"version":"..."} as on the server
```

Configure `.env` on your laptop:

```bash
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3.6:27b
# (whichever model you pulled on the server)
```

Note: `LLM_PROVIDER=ollama-local` is correct here — the code only sees `localhost:11434`; the tunnel does the rest.

Then `make ingest && make run`.

**Pros:** big models without cloud cost, fast on a LAN, data stays inside the team network.
**Cons:** depends on the server being up; needs an SSH tunnel running locally during work.

#### Daily workflow after first-time setup

```
Terminal 1 (server, persistent):  ollama serve   (in tmux / systemd)
Terminal 2 (laptop, on demand):   ssh -N -L 11434:localhost:11434 user@server
Terminal 3 (laptop, on demand):   make run
```

Close terminals 2 and 3 to stop work; the server keeps the model warm for next time.

---

### Quick reference — minimum `.env` for each path

```bash
# Path A — Anthropic
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-20250514
ANTHROPIC_API_KEY=sk-ant-...

# Path B — Local Ollama
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3:8b

# Path C — Remote Ollama (after tunnel is up)
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3.6:27b
```

All other `.env` values (chunk size, retriever top-k, vector store path, ...) have sensible defaults — leave them alone for a first run.

### Troubleshooting cheat sheet

| Symptom | Likely cause | Fix |
|---|---|---|
| `make run` errors about API key | Missing/wrong `_API_KEY` for your `LLM_PROVIDER` | Check `.env`; key must match provider |
| `Connection refused` to `localhost:11434` (Path B) | Ollama not running | `ollama serve &` or open the Ollama app |
| `Connection refused` to `localhost:11434` (Path C) | SSH tunnel not running | Re-run the `ssh -N -L ...` command |
| `model not found` | Model not pulled on the host where Ollama runs | `ollama pull <model>` on that host |
| First reply slow, second fast | Cold model load | Normal — model stays warm via `OLLAMA_KEEP_ALIVE` |
| Every reply takes 1–3+ minutes (local/remote Ollama) | Model is large and Analyzer sends many chunks | Lower `RETRIEVER_TOP_K=3` in `.env` (default is 3; raise to 5 only for fast cloud APIs) |
| Path C tunnel keeps dropping | Wi-Fi sleep / NAT timeouts | Use `autossh -M 0 -N -L 11434:localhost:11434 ...` |

---

## Makefile reference

| Command | What it does |
|---------|--------------|
| `make install` | Editable install + pre-commit hooks |
| `make ingest` | Run the RAG ingestion pipeline |
| `make run` | Start the Chainlit frontend (`app.py`) |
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
│   │   ├── llm_client.py       # Multi-provider LLM wrapper (Anthropic / OpenAI / Google / Ollama)
│   │   ├── schemas.py          # Pydantic dataclasses for cross-agent messages
│   │   ├── session_state.py    # Lightweight per-session state (JSON serializable)
│   │   ├── progress.py         # Progress Tracker (weak areas, streak, completion %)
│   │   ├── topic_catalog.py    # Framework topic list (RAG → fallback)
│   │   ├── exam_parser.py      # Parses chat commands for the exam registry
│   │   └── exceptions.py       # Shared custom exceptions
│   ├── rag/                    # Retrieval-Augmented Generation pipeline
│   │   ├── ingestion.py        # Doc download, chunking, embedding creation
│   │   ├── vector_store.py     # ChromaDB / FAISS abstraction
│   │   ├── retriever.py        # Query → top-k chunks
│   │   └── embeddings.py       # Embedding-model wrapper
│   ├── agents/                 # Multi-agent system
│   │   ├── base.py             # Abstract base class for agents
│   │   ├── analyzer.py         # Doc retrieval + summarisation (RAG consumer)
│   │   ├── generator.py        # Mind maps, concept cards, MCQs
│   │   ├── orchestrator.py     # Intent routing + session management
│   │   └── scheduler.py        # Adaptive learning plan up to deadline
│   ├── prompts/                # Version-controlled Jinja / raw prompt templates
│   │   ├── analyzer.py
│   │   ├── generator.py
│   │   ├── orchestrator.py
│   │   └── scheduler.py
│   └── frontend/               # Chainlit UI helpers (called from root app.py)
│       ├── chat_settings.py    # Provider/model selector panel
│       ├── provider_models.py  # Catalog of selectable models per provider
│       ├── onboarding.py       # Interactive onboarding (framework, level, deadline)
│       ├── route.py            # Maps user intents → agent calls + cl.Step UI
│       ├── renderers.py        # Mermaid HTML, streaming text, MCQ rendering
│       └── starters.py         # Suggested-prompt starter chips
├── app.py                      # Chainlit entry point — `chainlit run app.py -w`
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
│   ├── 02_generator_prototyping.ipynb
│   ├── 03_orchestrator_sketch.ipynb
│   └── 04_llm_client_demo.ipynb
├── docs/                       # Planning notes, agent summaries, MVP plan
├── DGX_OLLAMA_SETUP_PLAN.md    # Team-specific GPU server setup (Path C)
├── public/                     # Chainlit avatars, logos, theme
├── .chainlit/config.toml       # Chainlit UI config
├── Makefile                    # Conveniences for install / run / test
├── pyproject.toml              # Package metadata, tool configs (ruff, mypy, pytest)
├── environment.yaml            # Thin conda spec: python + faiss-cpu + `pip install -e ".[dev]"`
├── uv.lock                     # Optional reproducibility lock (for `uv sync`)
└── .pre-commit-config.yaml     # Git hooks (ruff, basic checks)
```

---

## Architecture overview

The Orchestrator routes each user message to **one** downstream component based on intent — the agents do not chain into each other except for the Analyzer→Generator handoff used by mind-map and concept-card requests.

```mermaid
graph TD
    U([User]) --> FE[Frontend / Chainlit]
    FE --> ORC[Orchestrator Agent]

    ORC -->|GET_OVERVIEW / EXPLAIN_CONCEPT / GENERATE_MINDMAP / PRACTICE_MCQ| ANA[Analyzer Agent]
    ANA --> RAG[(RAG Pipeline ChromaDB / FAISS)]
    RAG --> ANA
    ANA --> ORC

    ORC -->|GENERATE_MINDMAP / EXPLAIN_CONCEPT / PRACTICE_MCQ| GEN[Generator Agent]
    GEN --> ORC

    ORC -->|SCHEDULE_SESSION| SCH[Scheduler Agent]
    SCH --> ORC

    ORC -->|CHECK_PROGRESS| TRK[Progress Tracker]
    TRK --> ORC

    ORC --> FE
```

| Component | Responsibility |
|-----------|----------------|
| **Frontend (Chainlit)** | Onboarding, chat UI, settings panel, and rendering of orchestrator outputs (Mermaid HTML, streaming text, MCQs). |
| **Orchestrator Agent** | Classifies user intent via a **hybrid pipeline** (keyword fast-path → LLM fallback for ambiguous messages → conversational LLM reply for unclassifiable ones), enforces the onboarding gate, routes to the right downstream component, returns a unified `OrchestratorResponse`. Per-session caches memoise both classification and fallback results. |
| **Analyzer Agent** | Retrieves and summarises documentation chunks from the RAG pipeline. Used as context for Generator outputs. |
| **Generator Agent** | Produces Mermaid mind maps, concept summary cards, and multiple-choice questions grounded in the analyser's context. |
| **Scheduler Agent** | Builds a deterministic day-by-day learning plan up to the user's deadline (Ebbinghaus reviews + exam recaps). |
| **Progress Tracker** | Pure functions (no agent class) that derive completion %, weak areas, study streak, and a recommendation from `SessionState`. |
| **RAG Pipeline** | Ingests raw docs, chunks them, embeds them, and indexes them in a local vector store. |
| **Core** | Shared configuration, Pydantic schemas, LLM client wrapper, session state, exam parser, topic catalog, custom exceptions. |

---

## How to add a new agent (quick guide)

1. Subclass `BaseAgent` in `src/studymind/agents/<your_agent>.py` and implement `run(...)`.
2. Add any new prompt templates to `src/studymind/prompts/<your_agent>.py`.
3. If the agent introduces a new user intent, add it to `UserIntent` in `src/studymind/core/schemas.py`.
4. Wire the orchestrator routing logic in `src/studymind/agents/orchestrator.py` — add a keyword check in `_keyword_classify` (fast path), include the new intent in the LLM classifier prompt at `src/studymind/prompts/orchestrator.py` if it should be reachable via natural language, and add a branch in `run`.
5. Instantiate the agent in `app.py:on_chat_start` (or wherever the orchestrator is built) so it gets passed in.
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
| `ModuleNotFoundError: langchain_community` / `html2text` / `crawl4ai` | Your venv was built from an older `pyproject.toml` before these were added | Re-run `pip install -e ".[dev]"` inside the activated environment |
| `ANTHROPIC_API_KEY not set` (or similar) | `.env` missing the key for your selected `LLM_PROVIDER` | See [LLM setup](#llm-setup--pick-one-of-three-paths) — the key must match the provider |
| `make: command not found` | Make not installed | Run the explicit command instead: `chainlit run app.py -w` |
| `Connection refused` on `localhost:11434` | Ollama not running (Path B) or SSH tunnel down (Path C) | See [Troubleshooting cheat sheet](#troubleshooting-cheat-sheet) above |
| Integration tests fail / hang | Missing or invalid API keys | Check `.env` and run unit tests with `make test` while debugging |
| Pre-commit hooks fail on first push | Large files or formatting issues | Run `make format` and check for files > 5 MB before committing |
