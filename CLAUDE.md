# StudyMind — Claude Code Guide

## Project snapshot

StudyMind is a multi-agent AI learning assistant (Python 3.11+) that ingests official framework
documentation into a local vector store and uses a chain of agents to produce a learning roadmap,
mind maps, concept cards, MCQs, and an adaptive study schedule. The Streamlit frontend is the
deployment target. MVP framework: PyTorch. Team of 4, 22-day sprint (HSLU MSc course project).

**Current state:** The RAG pipeline (`rag/`) is fully implemented. Every agent in `agents/` and
every page in `frontend/` is a stub that raises `NotImplementedError`. No CI/CD exists yet.

---

## Quickstart

```bash
# 1. Create and activate the environment (mamba/conda recommended — faiss needs conda-forge)
mamba env create -f environment.yaml
conda activate studymind

# 2. Install package in editable mode + register pre-commit hooks
pip install -e ".[dev]"
pre-commit install

# 3. Configure secrets
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY at minimum

# 4. One-time: install Playwright for crawl4ai (needed for ingestion only)
crawl4ai-setup          # or: playwright install chromium

# 5. Build the RAG index (~5–10 min, internet required, downloads ~80 MB of models)
python -m studymind.rag.ingestion

# 6. Verify with unit tests (no API keys needed)
pytest tests/unit -v
```

On Windows, `make` may not be installed. Run the Makefile commands directly as shown above.

---

## Architecture

```
src/studymind/
├── core/        # Config singleton, LLM wrapper, Pydantic schemas, session state, exceptions
├── rag/         # Ingestion, ChromaDB vector store, embeddings, hybrid retriever
├── agents/      # BaseAgent + four stubs: analyzer, generator, orchestrator, scheduler
├── prompts/     # Version-controlled prompt templates — one module per agent
└── frontend/    # Streamlit entry point + page stubs (onboarding, chat, dashboard)
```

| Module | Owner | Status |
|--------|-------|--------|
| `core/` | Robin Girardin | Implemented |
| `rag/` | Andrin Kohler | Implemented |
| `agents/analyzer.py` | Andrin Kohler | Stub — SM-012 |
| `agents/generator.py` | Semrawit Haile | Stub — SM-020/022 |
| `agents/orchestrator.py` | Dongyuan Gao | Stub — SM-030/031 |
| `agents/scheduler.py` | Dongyuan Gao | Stub — SM-041 |
| `frontend/` | Robin Girardin | Stub — SM-001 |

Data directories (all gitignored):
- `data/raw/` — markdown files produced by the crawler
- `data/vectordb/` — persisted ChromaDB index
- `data/sessions/` — saved `SessionState` JSON files

---

## Development commands

| Task | Command |
|------|---------|
| Install (editable + dev) | `pip install -e ".[dev]"` |
| Install pre-commit hooks | `pre-commit install` |
| Build RAG index | `python -m studymind.rag.ingestion` |
| Run Streamlit app | `streamlit run src/studymind/frontend/app.py` |
| Unit tests | `pytest tests/unit -v` |
| All tests (needs API keys) | `pytest tests/ -v --tb=short` |
| Single test file | `pytest tests/unit/test_retriever.py -v` |
| Single test by name | `pytest -k "test_settings_loads" -v` |
| Integration tests only | `pytest -m integration -v` |
| Skip integration tests | `pytest -m "not integration" -v` |
| Lint | `ruff check src/ tests/` |
| Lint and auto-fix | `ruff check --fix src/ tests/` |
| Format | `ruff format src/ tests/` |
| Type-check | `mypy src/` |

---

## Coding conventions

### Non-negotiable singletons — never bypass these

```python
# Config — always import the singleton, never read os.environ directly
from studymind.core.config import settings
api_key = settings.anthropic_api_key   # correct
api_key = os.environ["ANTHROPIC_API_KEY"]  # WRONG

# LLM — always call llm_call(), never instantiate the Anthropic client directly
from studymind.core.llm_client import llm_call
response = llm_call(prompt, system=SYSTEM)   # correct
client = anthropic.Anthropic(api_key=...)    # WRONG — in agent code
```

### Prompts
All prompt strings live in `src/studymind/prompts/<agent_name>.py` as module-level constants
(`ANALYZER_SYSTEM`, `ANALYZER_USER_TEMPLATE`, etc.). Never embed prompt strings inline inside
agent methods. Reference the constants.

### Schemas
`core/schemas.py` holds all inter-agent Pydantic models. Any field change requires updating:
the consuming agent, its prompt template, its unit test, and `conftest.py` fixtures.
Changes need team sign-off — note ticket ID in the commit.

### Style (enforced by ruff at commit time)
- Line length: 100 characters
- Python 3.11+ (`match`, `StrEnum`, `X | Y` union syntax)
- Rules: E, F (pyflakes), I (isort), UP (pyupgrade)
- `pre-commit` runs `ruff --fix` + `ruff format` automatically on every commit

### Naming
- `snake_case` — functions, variables, modules
- `PascalCase` — classes
- `UPPER_CASE` — module-level constants (prompt templates, URL lists)
- `_underscore_prefix` — private module helpers (`_get_store`, `_rrf_merge`)

### Stub pattern
Unimplemented methods raise `NotImplementedError` (never `pass`).
Each stub includes its ticket ID and owner:
```python
# TODO(Andrin): implement retrieval + LLM summarisation  SM-012
raise NotImplementedError
```
Preserve these annotations when implementing a stub.

### mypy
`strict = false`, `ignore_missing_imports = true`. Annotate public function signatures;
internal helpers are not required to be fully typed.

---

## PR & commit conventions

Observed commit style: `type: short description` — e.g. `add: initial boilerplate`,
`fix: markdown rendering on GitHub`. Not strict conventional-commits tooling.
Branch naming: `SM-NNN/short-description` (ticket ID prefix).
6 commits total — project is at scaffolding stage. No PR template exists yet.

---

## Environment variables

| Variable | Required | Default in config.py | Description |
|----------|----------|---------------------|-------------|
| `ANTHROPIC_API_KEY` | **Yes** | — | Anthropic Claude API key |
| `OPENAI_API_KEY` | No | — | Optional; only if using OpenAI embeddings |
| `LLM_MODEL` | No | `claude-sonnet-4-20250514` | LLM model ID passed to the Anthropic API |
| `EMBEDDING_MODEL` | No | `BAAI/bge-small-en-v1.5` | HuggingFace bi-encoder model |
| `CHUNK_SIZE` | No | `450` | Max content tokens per chunk (model hard limit: 512) |
| `CHUNK_OVERLAP` | No | `50` | Token overlap between consecutive chunks |
| `RETRIEVER_TOP_K` | No | `5` | Chunks returned per `retrieve()` call |
| `VECTOR_STORE_BACKEND` | No | `chroma` | `chroma` or `faiss` |
| `VECTOR_STORE_PATH` | No | `data/vectordb` | Persisted vector index directory |
| `APP_ENV` | No | `dev` | `dev` or `prod` |
| `LOG_LEVEL` | No | `INFO` | Python logging level |

`RERANKER_MODEL` (`cross-encoder/ms-marco-MiniLM-L-6-v2`) and `RERANKER_CANDIDATES` (`20`)
are config-only defaults not yet in `.env.example`. Override by adding them to `.env`.

---

## Key dependencies

| Package | Role in this project |
|---------|---------------------|
| `anthropic` | Claude API client — all calls go through `llm_call()` in `core/llm_client.py` |
| `pydantic-settings` | Loads `.env` into the typed `Settings` singleton; used everywhere |
| `tenacity` | Retry decorator on `llm_call()` — 3 attempts, exponential back-off |
| `langchain` / `langchain-community` | `BM25Retriever`, `Chroma`, `HuggingFaceEmbeddings`, text splitters |
| `chromadb` | Persistent local vector store (cosine similarity, normalized embeddings) |
| `sentence-transformers` | BAAI/bge-small-en-v1.5 bi-encoder + `CrossEncoder` for reranking |
| `crawl4ai` | Playwright-based headless browser — fetches JS-rendered doc pages |
| `beautifulsoup4` + `html2text` | Extracts and converts semantic HTML content after crawl4ai fetch |
| `rank_bm25` | BM25 keyword index — keyword leg of the hybrid retriever |
| `streamlit` | Frontend framework — entry point `src/studymind/frontend/app.py` |

---

## Testing strategy

**Framework:** `pytest` with `pytest-asyncio` (`asyncio_mode = "auto"`) and `pytest-mock`.

**Unit tests** (`tests/unit/`) — no network, no API keys, milliseconds:
- `mock_llm_call` fixture — patches `studymind.core.llm_client.llm_call` → `"Mocked LLM response"`
- `mock_retrieve` fixture — patches `studymind.rag.retriever.retrieve` → 2 canned `list[dict]` chunks
- `sample_session` fixture — returns `SessionState(framework="PyTorch", deadline=2025-08-01, ...)`

**Integration tests** (`tests/integration/`) — require real API keys, marked
`@pytest.mark.integration`. Currently all skipped (`pytest.skip("Not yet implemented")`).

Run a single test:
```bash
pytest tests/unit/test_config.py::test_settings_loads -v
pytest -k "test_settings_loads" -v
```

**Current state:** All unit tests are stubs (`assert True`). The only meaningful assertion
is `test_settings_loads` which verifies `settings is not None`.

---

## Known gotchas & agent guardrails

### Files and directories — never edit manually
- `data/vectordb/` — generated by the ingestion pipeline; delete the whole directory to rebuild
- `data/raw/*.md` and `data/raw/manifest.json` — generated by crawl4ai + BeautifulSoup; delete to re-crawl
- `.pre-commit-config.yaml` — pinned hook revisions; bump versions deliberately only

### Destructive operations — confirm before running
- Deleting `data/raw/` triggers a full web crawl on next ingestion (~5–10 min, bandwidth-heavy)
- Deleting `data/vectordb/` triggers full re-embedding (downloads models + processes all chunks)
- The ingestion script skips crawling if `data/raw/*.md` exist, and skips embedding if
  `data/vectordb/chroma.sqlite3` exists — delete the relevant directory to force a rebuild

### Cross-module dependencies — if you change X, update Y
- `retrieve()` returns `list[dict]` with keys `text`, `source`, `url`, `section`.
  `AnalyzerOutput.source_chunks` is currently `list[str]` — **update the schema** when
  implementing `AnalyzerAgent.run()` or it will break at runtime.
- `MCQ` is referenced in `core/schemas.py` (`OrchestratorResponse.mcqs: list[MCQ]`) and
  `frontend/components.py` but **not defined anywhere**. Add it to `core/schemas.py` before
  implementing `GeneratorAgent` or any frontend MCQ component.
- `_get_bm25()` loads all documents from ChromaDB into memory. Calling `retrieve()` on an empty
  vector store raises `RAGError("Vector store is empty")` — run ingestion first.
- Changing any field in `core/schemas.py` cascades to: the consuming agent, its prompt template,
  its unit test stub, and the `mock_retrieve` / `sample_session` fixtures in `conftest.py`.

### Environment quirks
- Python 3.11 is required (`StrEnum`, `X | Y` union syntax used throughout core/).
- `faiss-cpu` must be installed via conda-forge on Windows (pip wheels are unreliable) — the
  `environment.yaml` handles this; plain `pip install` may fail silently.
- `crawl4ai` requires a one-time `crawl4ai-setup` (Playwright Chromium download) before
  `python -m studymind.rag.ingestion` will work.
- The cross-encoder reranker model downloads ~80 MB on the first `retrieve()` call and caches
  in `~/.cache/huggingface/`. First retrieval will be slow.
- `settings` is instantiated at module import time. A missing or malformed `.env` causes every
  import of any file that imports `settings` to fail immediately with a Pydantic validation error.
- After editing any `.py` file under `src/studymind/`, restart the Jupyter kernel before
  re-running notebook cells — Python caches module imports.

### Don't do / do instead
| Don't | Do instead |
|-------|-----------|
| `os.environ["ANTHROPIC_API_KEY"]` | `settings.anthropic_api_key` |
| `anthropic.Anthropic(api_key=...)` in agents | `llm_call(prompt, system=SYSTEM_PROMPT)` |
| Inline prompt strings in agent methods | Constants in `src/studymind/prompts/<agent>.py` |
| Tests that call real APIs under `tests/unit/` | Put in `tests/integration/` + `@pytest.mark.integration` |
| `pass` in unimplemented stubs | `raise NotImplementedError` |
