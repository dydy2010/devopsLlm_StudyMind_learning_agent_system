# StudyMind — Claude Code Guide

## Project snapshot

StudyMind is a multi-agent AI learning assistant (Python 3.11+) that ingests official framework
documentation into a local vector store and uses a chain of agents to produce a learning roadmap,
mind maps, concept cards, MCQs, and an adaptive study schedule. The Streamlit frontend is the
deployment target. MVP framework: PyTorch. Team of 4, 22-day sprint (HSLU MSc course project).

**Current state:** The RAG pipeline (`rag/`) is fully implemented. The Analyzer (`agents/analyzer.py`),
Orchestrator (`agents/orchestrator.py`), Scheduler (`agents/scheduler.py`), and progress tracker
(`core/progress.py`) are implemented. The Generator (`agents/generator.py`) has `generate_mindmap`
implemented; `generate_concept_card` is still a stub. The frontend (`frontend/`) is still stubbed.
No CI/CD exists yet.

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
| `agents/analyzer.py` | Andrin Kohler | Implemented — SM-012 |
| `agents/generator.py` | Semrawit Haile | Partial — `generate_mindmap` done, `generate_concept_card` stub — SM-020/022 |
| `agents/orchestrator.py` | Dongyuan Gao | Implemented — SM-030/031 |
| `agents/scheduler.py` | Dongyuan Gao | Implemented — SM-041 |
| `core/progress.py` | Dongyuan Gao | Implemented (progress tracker) |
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

# LLM — go through StudyMindLLMClient. There is currently no module-level llm_call() —
# each agent has its own small `_llm_call()` helper (see analyzer.py and generator.py)
# that reads settings.llm_provider + settings.llm_model and routes through StudyMindLLMClient.
# Defer the StudyMindLLMClient import inside the helper if your module needs to remain
# importable in environments without the full provider dependency tree (e.g. ollama).
from studymind.core.llm_client import StudyMindLLMClient   # correct (inside helper)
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
| `ANTHROPIC_API_KEY` | **Yes (if LLM_PROVIDER=anthropic)** | — | Anthropic Claude API key |
| `OPENAI_API_KEY` | No | — | Required if `LLM_PROVIDER=openai` |
| `GEMINI_API_KEY` | No | — | Required if `LLM_PROVIDER=google` |
| `OLLAMA_API_KEY` | No | — | Required if `LLM_PROVIDER=ollama-cloud` |
| `LLM_PROVIDER` | No | `anthropic` | One of: `anthropic`, `openai`, `ollama-local`, `ollama-cloud`, `google`. Read by the analyzer's `_llm_call()` helper |
| `LLM_MODEL` | No | `claude-sonnet-4-20250514` | LLM model ID passed to the active provider |
| `EMBEDDING_MODEL` | No | `BAAI/bge-small-en-v1.5` | HuggingFace bi-encoder model |
| `CHUNK_SIZE` | No | `450` | Max content tokens per chunk (model hard limit: 512) |
| `CHUNK_OVERLAP` | No | `50` | Token overlap between consecutive chunks |
| `RETRIEVER_TOP_K` | No | `5` | Chunks returned per `retrieve()` call |
| `VECTOR_STORE_BACKEND` | No | `chroma` | `chroma` or `faiss` |
| `VECTOR_STORE_PATH` | No | `data/vectordb` | Persisted vector index directory |
| `OUT_OF_SCOPE_SCORE_THRESHOLD` | No | `-2.0` | Cross-encoder logit cut-off; max reranker score below this → analyzer marks query off-topic |
| `ANALYZER_SUBQUERY_COUNT` | No | `4` | Number of LLM-generated sub-queries when the user asks a broad question |
| `ANALYZER_REINFORCEMENT_CHUNKS` | No | `2` | Extra chunks pulled when the resolved topic is a weak area |
| `APP_ENV` | No | `dev` | `dev` or `prod` |
| `LOG_LEVEL` | No | `INFO` | Python logging level |

`RERANKER_MODEL` (`cross-encoder/ms-marco-MiniLM-L-6-v2`) and `RERANKER_CANDIDATES` (`20`)
are config-only defaults not yet in `.env.example`. Override by adding them to `.env`.

---

## Key dependencies

| Package | Role in this project |
|---------|---------------------|
| `anthropic` | Claude API client — wrapped by `StudyMindLLMClient` in `core/llm_client.py` |
| `openai` / `google-genai` / `ollama` | Alternative LLM provider SDKs, all behind `StudyMindLLMClient` |
| `pydantic-settings` | Loads `.env` into the typed `Settings` singleton; used everywhere |
| `tenacity` | Retry decorator for LLM calls — 3 attempts, exponential back-off |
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
- `mock_llm_call` fixture — patches `studymind.core.llm_client.llm_call`. NOTE: that symbol
  does not exist in the current codebase, so this fixture is a silent no-op. Patch each
  agent's local `_llm_call` directly via `mocker.patch("studymind.agents.<agent>._llm_call", ...)`
  instead. See [tests/unit/test_analyzer.py](tests/unit/test_analyzer.py) for the pattern.
- `mock_retrieve` fixture — patches `studymind.rag.retriever.retrieve` → 2 canned `list[dict]` chunks
  WITHOUT a `score` field. The analyzer treats `score is None` as "no signal — in-scope".
  Tests exercising the out-of-scope branch must override `return_value` with score-bearing chunks.
- `sample_session` fixture — returns `SessionState(framework="PyTorch", deadline=2025-08-01, ...)`

**Integration tests** (`tests/integration/`) — require real API keys, marked
`@pytest.mark.integration`. Currently all skipped (`pytest.skip("Not yet implemented")`).

Run a single test:
```bash
pytest tests/unit/test_config.py::test_settings_loads -v
pytest -k "test_settings_loads" -v
```

**Current state:** Real (non-stub) tests exist for `config`, `session_state`, `topic_catalog`,
`retriever`, `progress`, `scheduler`, `analyzer`, and `tracker`. The Generator, LLM-client,
and Orchestrator test modules are blocked at collection time by a missing `ollama` package
(`llm_client.py` imports it at module top). Until that is resolved, run the working subset:
```bash
pytest tests/unit \
  --ignore=tests/unit/test_llm_client.py \
  --ignore=tests/unit/test_generator.py \
  --ignore=tests/unit/test_orchestrator.py -v
```
Also note: `tests/unit/test_config.py` has 6 pre-existing failures unrelated to current work
(it expects `env_file=".env.dev"` but the production config uses `".env"`).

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
- `retrieve()` returns `list[dict]` with keys `text`, `source`, `url`, `section`, and
  (optionally) `score` when called with `return_scores=True`. The Analyzer wraps each dict
  in `SourceChunk` (which now has a `score: float | None` field) before further processing.
- `AnalyzerOutput.source_chunks` is `list[SourceChunk]` (NOT `list[str]`). It also carries
  `is_in_scope`, `intent`, and `is_weak_area`. The Orchestrator short-circuits the Generator
  when `is_in_scope=False` — preserve that behaviour if you touch the orchestration flow.
- `AnalyzerIntent` is a `Literal[GET_OVERVIEW, GENERATE_MINDMAP, EXPLAIN_CONCEPT]` alias.
  Passing any other `UserIntent` to `AnalyzerAgent.run(..., intent=...)` is a type error.
- `MCQ` IS defined in `core/schemas.py` now; the original gotcha note is stale.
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
- `core/llm_client.py` imports `ollama` at module top. If the package is missing in the env,
  ANY import of `StudyMindLLMClient` fails — which currently breaks `test_llm_client.py`,
  `test_generator.py`, and `test_orchestrator.py` at collection. The Analyzer works around
  this by importing `StudyMindLLMClient` inside its `_llm_call()` helper (deferred until
  call time). To run the affected tests, either `pip install ollama` or apply the same
  lazy-import pattern in `agents/generator.py`.

### Don't do / do instead
| Don't | Do instead |
|-------|-----------|
| `os.environ["ANTHROPIC_API_KEY"]` | `settings.anthropic_api_key` |
| `anthropic.Anthropic(api_key=...)` in agents | A local `_llm_call()` that routes through `StudyMindLLMClient` (see `agents/analyzer.py`) |
| Inline prompt strings in agent methods | Constants in `src/studymind/prompts/<agent>.py` |
| Tests that call real APIs under `tests/unit/` | Put in `tests/integration/` + `@pytest.mark.integration` |
| `pass` in unimplemented stubs | `raise NotImplementedError` |

---

## Analyzer Agent — SM-012 (recently implemented)

The Analyzer turns a raw user question into a structured `AnalyzerOutput` consumed by the
Generator and Orchestrator. It implements six behaviours in one pass through `run()`:

1. **Query preprocessing** ([analyzer.py:_classify_query_breadth, _reformulate, _is_followup, _resolve_followup, _decompose_broad_query](src/studymind/agents/analyzer.py))
   - `_classify_query_breadth()` makes an LLM call (temperature=0, prompts: `CLASSIFY_SYSTEM` /
     `CLASSIFY_USER_TEMPLATE`) to decide whether the query is "broad" or "specific". This
     replaced an earlier regex (`BROAD_QUERY_PATTERN`) which was brittle to paraphrases.
   - Specific queries get the framework name prefixed (cheap, no LLM) to bias BGE retrieval.
   - Broad queries are decomposed into `ANALYZER_SUBQUERY_COUNT` sub-queries via the LLM,
     seeded with the framework's canonical topic catalog.
   - Pronoun follow-ups ("explain it more deeply") are rewritten using the last 2
     conversation turns, but ONLY if no token in the query overlaps with the framework
     catalog (so "tell me more about tensors" is left alone).
2. **Retrieval** ([rag/retriever.py](src/studymind/rag/retriever.py))
   - Calls `retrieve(query, return_scores=True)` to get cross-encoder scores alongside chunks.
   - For broad queries, runs retrieval per sub-query, min-max normalises scores within each
     sub-query (so easy/hard queries are comparable), and dedupes on `(source, section)`.
3. **Out-of-scope short-circuit** — if the highest reranker score is below
   `OUT_OF_SCOPE_SCORE_THRESHOLD`, skip everything else and return `is_in_scope=False` plus
   a template message (`OUT_OF_SCOPE_TEMPLATE`). The Orchestrator detects this and skips the
   Generator. `score is None` (test fixtures without explicit scores) is treated as in-scope.
4. **Topic canonicalisation** ([analyzer.py:_canonicalize_topic](src/studymind/agents/analyzer.py)) —
   three-stage cascade, cheap first:
   1. Token-subset match: chunk section breadcrumb contains all tokens of a catalog entry.
   2. Token overlap between query and catalog (no LLM).
   3. LLM fallback with the catalog as a closed multiple-choice list.
   The canonical name is what the Orchestrator passes to `session.update_topics_covered()`.
5. **Weak-area reinforcement** — if the canonical topic is in `session.get_weak_areas()`, an
   extra `retrieve()` call pulls in `ANALYZER_REINFORCEMENT_CHUNKS` foundational chunks, and
   the system prompt switches on `REINFORCEMENT_NOTE`.
6. **Level- and intent-conditioned summarisation** — the system prompt fills in
   `LEVEL_GUIDANCE[session.target_level]` (BEGINNER/INTERMEDIATE/ADVANCED), and the user
   prompt picks one of three templates by `intent`:
   - `GET_OVERVIEW` → 4-6 sentence paragraph with inline citations `[1]`, `[2]`, …
   - `GENERATE_MINDMAP` → hierarchical bullet outline (consumed by Generator's Mermaid step;
     citations omitted here to avoid breaking the downstream Mermaid parsing).
   - `EXPLAIN_CONCEPT` → 5-section concept card (Definition / When / Key API / Code / Pitfall),
     with inline citations in every section except the fenced code block.

   Citation indices `[n]` reference the chunk numbers shown in the prompt; the chunks are
   labelled with their index in `_format_chunks_for_prompt()`. Smaller models
   (e.g. `gemma3n:e2b`) may inconsistently follow the citation instruction — larger models
   (Claude, GPT-4, Gemini 2.5) are reliable.

### Suggested next steps
- **Generator parity**: copy the analyzer's lazy-import + provider-respecting `_llm_call()` into
  `agents/generator.py`. Today it hardcodes `provider="openai"`, which means it ignores
  `settings.llm_provider` and `settings.llm_model`. Doing this will also fix the broken
  collection of `test_generator.py` / `test_orchestrator.py`.
- **Implement `GeneratorAgent.generate_concept_card`** — Analyzer already supplies the right
  shape (`ANALYZER_USER_TEMPLATE_CONCEPT_CARD` gives a 5-section outline ready to parse).
- **Frontend wiring** (`frontend/`) — display `AnalyzerOutput.source_chunks` as citations under
  every chat reply; `SourceChunk` now carries `url` + `section` so this is straightforward.
- **MCQ flow** — `OrchestratorResponse.mcqs` exists but no agent emits MCQs yet; intent
  routing already accepts `PRACTICE_MCQ`.
- **Integration tests** for the analyzer — `tests/integration/test_analyzer.py` (new file)
  with `@pytest.mark.integration`; assert that `run("explain autograd", session)` returns
  an in-scope output containing torch-autograd terminology against a real vector store.
- **Repair `mock_llm_call` fixture** in `conftest.py` — either point it at each agent's local
  `_llm_call`, or introduce a real module-level `llm_call()` in `core/llm_client.py`.
