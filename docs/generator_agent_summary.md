# Generator Agent — Implementation Summary (SM-020, SM-021, SM-022)

**Branch:** `feature/generator_agent`
**Status:** Implemented and tested

This document describes the complete implementation of the `GeneratorAgent`, the
agent responsible for producing learning artefacts from structured Analyzer output.
It is the single source of truth for how the Generator works, what files were
modified, and how teammates can integrate or extend it.

---

## Table of contents

1. [What the Generator does](#1-what-the-generator-does)
2. [End-to-end pipeline](#2-end-to-end-pipeline)
3. [The three artefacts (in depth)](#3-the-three-artefacts-in-depth)
4. [File-by-file changes](#4-file-by-file-changes)
5. [Configuration and environment variables](#5-configuration-and-environment-variables)
6. [How to use the Generator from your code](#6-how-to-use-the-generator-from-your-code)
7. [Testing](#7-testing)
8. [Known limitations and future work](#8-known-limitations-and-future-work)
9. [Quick reference for teammates](#9-quick-reference-for-teammates)

---

## 1. What the Generator does

The Generator turns a structured `AnalyzerOutput` into one of three learning
artefacts: a **Mermaid mind map**, a **concept summary card**, or a **set of
MCQs**. It is always called after the Analyzer and never touches the RAG pipeline
or `SessionState` directly.

```text
                    ┌─────────────────────┐
  AnalyzerOutput ──►│   GeneratorAgent    │──► MindMapOutput
  + session         │                     │    ConceptCard
  (MCQs only)       │  calls LLM,         │    list[MCQ]
                    │  parses output,     │
                    │  retries once       │
                    └─────────────────────┘
```

The Generator is **stateless**. It reads from `AnalyzerOutput` and `SessionState`
(for `target_level` in MCQs) but never mutates either. The Orchestrator owns all
state updates.

**Key inputs per artefact:**

| Method | Required inputs |
|--------|----------------|
| `generate_mindmap(analyzer_output)` | `AnalyzerOutput` (topic + summary) |
| `generate_concept_card(concept, analyzer_output)` | concept string + `AnalyzerOutput` |
| `generate_mcqs(analyzer_output, session, n=5)` | `AnalyzerOutput` + `SessionState.target_level` |

**Key outputs:**

- `MindMapOutput` — `mermaid_source: str` (valid Mermaid syntax) + `topic: str`
- `ConceptCard` — 5 fields: `concept`, `definition`, `when_to_use`, `key_api`, `code_example`, `pitfall`
- `list[MCQ]` — each MCQ has `question`, `choices` (A/B/C/D), `correct_answer`, `explanation`

---

## 2. End-to-end pipeline

All three artefact methods follow the same one-retry pattern:

```text
AnalyzerOutput (+ session for MCQs)
    │
    ├── Build user prompt from template
    │
    ├── _llm_call(prompt, system=..., temperature=T1)
    │
    ├── Parse response
    │       ├─ valid  ──► return artefact
    │       └─ invalid ──► append retry suffix to prompt
    │
    ├── _llm_call(prompt + retry_suffix, system=..., temperature=T2)
    │       (T2 < T1 — lower temperature for more deterministic formatting)
    │
    ├── Parse response again
    │       ├─ valid  ──► return artefact
    │       └─ invalid ──► raise AgentError
    │
    └── Orchestrator catches AgentError and returns a fallback message
```

The Orchestrator always checks `analysed.is_in_scope` before calling the
Generator — if the Analyzer returned out-of-scope, the Generator is never invoked.

---

## 3. The three artefacts (in depth)

### 3.1 Mermaid mind map (SM-020)

**Prompt contract** (`MINDMAP_SYSTEM` / `MINDMAP_USER_TEMPLATE`):
- The LLM must return a fenced ` ```mermaid ``` ` block.
- Every non-root node must carry a bracketed `[why: ...]` or `[how: ...]`
  annotation explaining its learning significance.
- The root is the topic name in double parentheses: `root((topic))`.

**Validation (`_extract_mermaid` + `_validate_mermaid`):**
1. Regex extracts the content inside the ` ```mermaid ``` ` fence.
2. Structural check: must contain `mindmap` keyword, a `root((...))` node,
   at least one child, and no stray backtick fences inside the source.

**Retry:** appends `MINDMAP_RETRY_SUFFIX` and drops temperature to `0.1`.

**Returns:** `MindMapOutput(mermaid_source=..., topic=analyzer_output.topic)`

**Known gap:** if the RAG vectordb does not contain chunks specific to the
queried topic, the Analyzer returns generic overview content and the mindmap
reflects that — not a Generator bug. Check `analysed.is_in_scope` and
`analysed.topic` before generating. See §8.

---

### 3.2 Concept summary card (SM-021)

**Prompt contract** (`CONCEPT_CARD_SYSTEM` / `CONCEPT_CARD_USER_TEMPLATE`):
The LLM must return exactly five labeled `## Section` blocks in this order:

```
## Definition
## When to Use
## Key API
## Code
## Pitfall
```

No prose before or after the five sections.

**Parsing (`_parse_concept_card`):**
- `re.split(r"^##\s+", raw, flags=re.MULTILINE)` splits on section headers.
- Each part is split on the first newline to get `(header, body)`.
- The `Code` section body is further stripped of its ` ```python ``` ` fence
  via `_CODE_FENCE_RE` to store only the raw snippet.
- Returns `None` if any of the five sections is missing or empty.

**Retry:** appends `CONCEPT_CARD_RETRY_SUFFIX` listing the five required
sections, drops temperature to `0.1`.

**Returns:** `ConceptCard` with all five fields populated.

**Schema:** `ConceptCard` was updated from a 4-field placeholder to:

```python
class ConceptCard(BaseModel):
    concept: str
    definition: str      # 2-3 sentence definition
    when_to_use: str     # 1-2 sentences on practical application
    key_api: str         # most important classes/functions (prose or bullets)
    code_example: str    # minimal runnable Python snippet (fence stripped)
    pitfall: str         # 1-2 sentences on the most common mistake
```

`related_concepts` was dropped in favour of `pitfall`. This is a known gap
relative to the original AC (see §8).

---

### 3.3 Multiple-choice questions (SM-022)

**Prompt contract** (`MCQ_SYSTEM` / `MCQ_USER_TEMPLATE`):
- The LLM must return a bare JSON array — no prose, no markdown fences.
- Each element must have exactly: `question`, `choices` (`{A, B, C, D}`),
  `correct_answer` (one of `A/B/C/D`), `explanation`.
- Difficulty is calibrated via `session.target_level` passed into the prompt.

**Parsing (`_parse_mcqs`):**
- Optional markdown fences are stripped via `_JSON_FENCE_RE` before parsing.
- `json.loads()` on the cleaned text.
- Each item is validated: `choices` keys must be exactly `{A, B, C, D}`;
  `correct_answer` must be in that set; `question` and `explanation` must be
  non-empty strings.
- Returns `None` on any parse or validation error.

**Retry:** appends `MCQ_RETRY_SUFFIX` reminding the LLM to output only JSON,
drops temperature to `0.3`.

**Returns:** `list[MCQ]` of length `n` (default 5).

**Difficulty threading:** `session.target_level` (a `ProficiencyLevel` StrEnum:
`BEGINNER` / `INTERMEDIATE` / `ADVANCED`) is interpolated directly into
`MCQ_USER_TEMPLATE` so the LLM calibrates question complexity automatically.

---

## 4. File-by-file changes

### 4.1 `src/studymind/agents/generator.py`

Full implementation replacing the partial stub. Key additions:

**`_API_KEY_FOR_PROVIDER` dict** — maps each provider string to the matching
`settings` attribute name:

```python
_API_KEY_FOR_PROVIDER: dict[str, str] = {
    "anthropic":    "anthropic_api_key",
    "openai":       "openai_api_key",
    "ollama-local": "ollama_api_key",
    "ollama-cloud": "ollama_api_key",
    "google":       "gemini_api_key",
}
```

**`_llm_call()` helper** — provider-agnostic, lazy-import pattern (mirrors
`agents/analyzer.py` exactly):

```python
def _llm_call(prompt: str, *, system: str = "", temperature: float = 0.3) -> str:
    from studymind.core.llm_client import StudyMindLLMClient  # lazy import

    provider     = settings.llm_provider
    api_key_attr = _API_KEY_FOR_PROVIDER.get(provider, "anthropic_api_key")
    api_key      = getattr(settings, api_key_attr, None) or ""
    client = StudyMindLLMClient(
        provider=provider, model_name=settings.llm_model, api_key=api_key
    )
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return "".join(
        chunk if isinstance(chunk, str) else chunk.get("content", "")
        for chunk in client.chat(messages, stream=False)
    )
```

The lazy import keeps `generator.py` importable in environments without
`ollama` (CI, unit tests with mocks). This also fixed broken collection of
`test_generator.py` and `test_orchestrator.py`.

**New private helpers:**

| Helper | Purpose |
|--------|---------|
| `_extract_mermaid(raw)` | Pull diagram source from ` ```mermaid ``` ` fence |
| `_validate_mermaid(source)` | Structural check: mindmap keyword, root node, children |
| `_parse_concept_card(raw, concept)` | Split on `## ` headers, strip code fence, return `ConceptCard \| None` |
| `_parse_mcqs(raw)` | Strip JSON fence, `json.loads`, validate structure, return `list[MCQ] \| None` |

**New public methods:** `generate_concept_card`, `generate_mcqs`.

### 4.2 `src/studymind/core/schemas.py`

`ConceptCard` updated from 4-field placeholder to 5-section structure.
`related_concepts` removed; `pitfall` added. Schema change noted in commit
with ticket SM-022 — team sign-off required.

### 4.3 `src/studymind/prompts/generator.py`

Full rewrite. New constants:

| Constant | Purpose |
|----------|---------|
| `MINDMAP_SYSTEM` | Enforces Mermaid syntax + why/how annotations |
| `MINDMAP_USER_TEMPLATE` | `{topic}`, `{summary}`, `{level}` slots |
| `MINDMAP_RETRY_SUFFIX` | Appended on first parse failure |
| `CONCEPT_CARD_SYSTEM` | Enforces 5-section `## Header` structure |
| `CONCEPT_CARD_USER_TEMPLATE` | `{concept}`, `{summary}` slots |
| `CONCEPT_CARD_RETRY_SUFFIX` | Lists the five required section names |
| `MCQ_SYSTEM` | Enforces bare JSON array contract, no prose |
| `MCQ_USER_TEMPLATE` | `{n}`, `{topic}`, `{level}`, `{summary}` slots |
| `MCQ_RETRY_SUFFIX` | Reminds LLM to output only JSON |

### 4.4 `src/studymind/agents/orchestrator.py`

**`_ARTIFACT_INTENTS` extended** — added `UserIntent.PRACTICE_MCQ` so
conversation history is stored as a compact one-liner instead of the full
MCQ JSON payload.

**`PRACTICE_MCQ` branch wired** — replaced the `NotImplementedError` placeholder:

```python
elif intent == UserIntent.PRACTICE_MCQ:
    analysed = self.analyzer.run(
        user_message, session, intent=UserIntent.GET_OVERVIEW
    )
    if not analysed.is_in_scope:
        response = OrchestratorResponse(intent=intent, message=analysed.summary)
    else:
        session.update_topics_covered(analysed.topic)
        mcqs = self.generator.generate_mcqs(analysed, session)
        message = f"Generated {len(mcqs)} practice questions for {analysed.topic}."
        response = OrchestratorResponse(intent=intent, message=message, mcqs=mcqs)
```

`GET_OVERVIEW` intent is used for the Analyzer call (rather than a new
`PRACTICE_MCQ` intent) to avoid touching the narrow `AnalyzerIntent` type
alias which is already in a separate PR (`feature/analyzer_agent`).

### 4.5 `src/studymind/frontend/components.py`

Full implementation from stubs. Four render functions:

| Function | What it renders |
|----------|----------------|
| `render_mermaid(mermaid_source)` | Native Streamlit `st.markdown` with ` ```mermaid ``` ` fence |
| `render_concept_card(card)` | Subheader, definition, When to Use expander, key_api markdown, `st.code`, `st.warning` pitfall |
| `render_mcq(mcq, *, key="")` | `st.radio(index=None)` quiz mode + `st.expander` reveal with ✓/✗ feedback |
| `render_mcqs(mcqs)` | Loops `render_mcq` with unique keys + running score counter |

These are pure rendering functions — no business logic, no LLM calls.
The caller passes validated artefacts produced by the Generator.

### 4.6 `tests/unit/test_generator.py`

57 tests total — all pass. New test classes:

| Class | What it covers |
|-------|---------------|
| `TestParseConceptCard` | Section parsing, missing sections, code fence stripping |
| `TestGenerateConceptCardHappyPath` | Valid first-attempt response → `ConceptCard` |
| `TestGenerateConceptCardRetry` | Malformed first → valid second → `ConceptCard`, `call_count == 2` |
| `TestParseMcqs` | JSON parsing, fence stripping, validation edge cases |
| `TestGenerateMcqsHappyPath` | Valid JSON array → `list[MCQ]`, length 5 |
| `TestGenerateMcqsRetry` | Invalid JSON first → valid second → MCQs returned |

Patch target for all tests: `studymind.agents.generator._llm_call`.

Pre-existing fixture bug fixed: `source_chunks=["url"]` (invalid `list[str]`)
changed to `source_chunks=[]` (`list[SourceChunk]`) across all fixtures.

### 4.7 `notebooks/02_generator_prototyping.ipynb`

New notebook replacing `02_mindmap_prototyping.ipynb` (deleted). Structure:

| Section | Content |
|---------|---------|
| §0 Setup | Provider-agnostic key check via `_API_KEY_FOR_PROVIDER`; `os.chdir` to project root |
| §1 Mermaid syntax primer | Hand-crafted diagram + `_validate_mermaid` edge cases |
| §2 Shared setup | `SessionState`, `AnalyzerAgent`, `GeneratorAgent` instances |
| §3 Mindmap end-to-end | Two queries, `is_in_scope` guard, inline CDN render |
| §4 Concept card end-to-end | Real Analyzer call → `generate_concept_card` → styled HTML panel |
| §5 MCQ end-to-end | Real Analyzer call → `generate_mcqs` → HTML quiz with `<details>` toggle |
| §6 Validation & retry internals | Mock-based retry simulation for all 3 artefact types |
| §7 AC checklist | Pass/fail assertions for all acceptance criteria |

### 4.8 `scripts/smoke_generator_test.py`

New smoke script with 4 scenarios:

| Scenario CLI key | What it exercises |
|-----------------|-------------------|
| `mindmap` | `generate_mindmap` via Orchestrator |
| `concept` | `generate_concept_card` via Orchestrator |
| `mcqs` | `generate_mcqs` via Orchestrator |
| `inter-mm` | Intermediate-level mindmap |

```bash
python -m scripts.smoke_generator_test          # all 4 scenarios
python -m scripts.smoke_generator_test concept  # single scenario
```

Requires `.env` configured + `data/vectordb/` populated (`make ingest`).

---

## 5. Configuration and environment variables

No new env variables introduced. The Generator reads the same variables as
the Analyzer:

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `anthropic` | One of: `anthropic`, `openai`, `ollama-local`, `ollama-cloud`, `google` |
| `LLM_MODEL` | `gemini-2.5-flash-lite` | Model name passed to the active provider |

**Gotcha — notebook working directory:** `settings` resolves `.env` and
`VECTOR_STORE_PATH` relative to the process working directory. When Jupyter is
launched from `notebooks/`, both `.env` and `data/vectordb/` are looked up
one level too deep. Always launch Jupyter from the project root:

```bash
cd /path/to/Group-2
conda activate studymind
jupyter notebook
```

Or add `os.chdir("/path/to/Group-2")` as the very first notebook cell before
any `studymind` imports.

---

## 6. How to use the Generator from your code

### From the Orchestrator (existing integration)

The Orchestrator already calls the Generator — see `agents/orchestrator.py`.
The pattern for each intent:

```python
# Mind map
analysed = analyzer.run(user_message, session, intent=UserIntent.GENERATE_MINDMAP)
if analysed.is_in_scope:
    mindmap = generator.generate_mindmap(analysed)
    # mindmap.mermaid_source → pass to render_mermaid()

# Concept card
analysed = analyzer.run(user_message, session, intent=UserIntent.EXPLAIN_CONCEPT)
if analysed.is_in_scope:
    card = generator.generate_concept_card(user_message, analysed)
    # card.definition, card.code_example, etc.

# MCQs
analysed = analyzer.run(user_message, session, intent=UserIntent.GET_OVERVIEW)
if analysed.is_in_scope:
    mcqs = generator.generate_mcqs(analysed, session, n=5)
    # list[MCQ] → pass to render_mcqs()
```

Always guard with `is_in_scope` — passing an out-of-scope `AnalyzerOutput`
to the Generator will produce a mindmap or card built from irrelevant content.

### For the Frontend (for Robin)

All three render functions are in `src/studymind/frontend/components.py`.
Wire them to `OrchestratorResponse` fields in `app.py`:

```python
from studymind.frontend.components import (
    render_mermaid, render_concept_card, render_mcqs
)

response = orchestrator.run(user_message, session)

st.markdown(response.message)

if response.mindmap:
    render_mermaid(response.mindmap.mermaid_source)
elif response.concept_card:
    render_concept_card(response.concept_card)
elif response.mcqs:
    render_mcqs(response.mcqs)
```

### For the Analyzer (for Andrin)

The Generator only consumes `analysed.topic` and `analysed.summary`. No
changes to `AnalyzerOutput` are needed. If you change the summary format for
`GENERATE_MINDMAP` or `EXPLAIN_CONCEPT` intents, verify that the Generator's
prompts still produce valid output — the LLM sees the summary as context.

---

## 7. Testing

### Unit tests (no API keys needed)

```bash
PYTHONPATH=src pytest tests/unit/test_generator.py -v
```

All 57 tests pass in <2 seconds. They patch `studymind.agents.generator._llm_call`
directly — no network or LLM is touched.

**Important:** use `PYTHONPATH=src` if the editable install path in your venv
points to a different directory. This is a known issue when the repo is cloned
to multiple locations.

To run the full unit suite (excluding the broken `test_llm_client.py`):

```bash
PYTHONPATH=src pytest tests/unit --ignore=tests/unit/test_llm_client.py -v
```

If you add a new method or branch, follow this pattern:

```python
def test_my_new_branch(mocker, sample_session):
    mocker.patch(
        "studymind.agents.generator._llm_call",
        return_value="<valid LLM response>",
    )
    agent = GeneratorAgent()
    result = agent.generate_mindmap(sample_analyzer_output)
    assert result.topic == "Autograd"
    # branch-specific assertions
```

### Smoke test (requires `.env` + vector store)

```bash
python -m scripts.smoke_generator_test
python -m scripts.smoke_generator_test concept
```

### Integration tests

Not yet written. Plan: `tests/integration/test_generator.py` with
`@pytest.mark.integration`, asserting that a real Analyzer + Generator chain
returns a valid `MindMapOutput` for `"explain autograd"` against the live
vector store and LLM.

---

## 8. Known limitations and future work

### Limitations

1. **`ConceptCard` missing `related_concepts`.** The original AC specifies a
   "list of related components" field. The current schema has `pitfall` instead.
   Options: add `related_concepts: list[str]` back alongside `pitfall` (schema
   change, needs team sign-off — note SM-022), or accept `key_api` as a proxy
   for related API components.

2. **Concept card tested with only 1 PyTorch component.** AC requires 3
   components (`autograd`, `nn.Linear`, `DataLoader`). Current tests cover
   only `autograd`. Add `nn.Linear` and `DataLoader` fixtures to
   `test_generator.py`.

3. **Generic mindmap when RAG coverage is shallow.** If the vectordb does not
   contain chunks specific to the queried topic, the Analyzer resolves to a
   generic topic (e.g. `"PyTorch documentation"`) and the mindmap reflects
   that. This is a RAG scope issue — not a Generator bug — but the symptom is
   a mindmap that looks the same for different queries. Guard in notebook cells:
   ```python
   if not analysed.is_in_scope or analysed.topic == session.framework:
       print("Topic too generic — try a more specific query or expand the RAG index.")
   ```

4. **`test_orchestrator.py` — 2 pre-existing failures now visible.**
   `_FakeAnalyzer.run(self, query: str)` doesn't accept `session` or `intent`
   kwargs. Was hidden before by the ollama collection error; now visible since
   the lazy import fix unblocked collection. Dongyuan needs to update
   `_FakeAnalyzer` to match the real `AnalyzerAgent.run(message, session, intent=...)`
   signature.

5. **`frontend/app.py` not yet wired.** `components.py` is implemented but
   `app.py` is still a stub. Robin needs to read `OrchestratorResponse` fields
   and call the right render function per intent (see §6 above for the pattern).

6. **No streaming.** All LLM calls use `stream=False`. Fine for current
   artefact sizes; revisit if larger outputs become common.

### Suggested next steps

- **Wire `frontend/app.py`** — plug `render_mermaid`, `render_concept_card`,
  `render_mcqs` into the chat response display (Robin).
- **Add `related_concepts` to `ConceptCard`** — team decision needed (SM-022).
- **Add concept card tests for `nn.Linear` and `DataLoader`** — complete AC coverage.
- **Fix `_FakeAnalyzer` in `test_orchestrator.py`** — update stub signature (Dongyuan).
- **Integration tests** — `tests/integration/test_generator.py` against real
  vector store and LLM.
- **Expand RAG crawl** — add specific PyTorch doc pages for `nn.Transformer`,
  attention mechanisms, etc. so topic-specific mindmaps are possible.

---

## 9. Quick reference for teammates

### "How do I…"

| Task | Answer |
|------|--------|
| Generate a mindmap | `GeneratorAgent().generate_mindmap(analyzer_output)` |
| Generate a concept card | `GeneratorAgent().generate_concept_card(concept, analyzer_output)` |
| Generate MCQs | `GeneratorAgent().generate_mcqs(analyzer_output, session, n=5)` |
| Render in Streamlit | Import from `studymind.frontend.components` — see §6 |
| Check if topic is specific | `analysed.topic != session.framework` before generating |
| Run unit tests | `PYTHONPATH=src pytest tests/unit/test_generator.py -v` |
| Run smoke test | `python -m scripts.smoke_generator_test <scenario>` |
| Add a new provider | Add entry to `_API_KEY_FOR_PROVIDER` in `agents/generator.py` |
| Change MCQ count | Pass `n=<count>` to `generate_mcqs()` |
| Change difficulty | Set `session.target_level` (`BEGINNER` / `INTERMEDIATE` / `ADVANCED`) |

### Files modified this session

| File | Change |
|------|--------|
| `src/studymind/agents/generator.py` | Fixed `_llm_call` (provider-agnostic, lazy import); added `_parse_concept_card`, `_parse_mcqs`, `generate_concept_card`, `generate_mcqs` |
| `src/studymind/core/schemas.py` | `ConceptCard` updated to 5-section structure; `related_concepts` removed |
| `src/studymind/prompts/generator.py` | Rewrote MCQ prompts (strict JSON contract) and concept-card prompts (5-section `## headers`) |
| `src/studymind/agents/orchestrator.py` | Wired `PRACTICE_MCQ` branch; added `PRACTICE_MCQ` to `_ARTIFACT_INTENTS` |
| `src/studymind/frontend/components.py` | Implemented `render_mermaid`, `render_concept_card`, `render_mcq`, `render_mcqs` |
| `tests/unit/test_generator.py` | 57 tests total — all pass |
| `notebooks/02_generator_prototyping.ipynb` | New notebook (replaces `02_mindmap_prototyping.ipynb`) |
| `scripts/smoke_generator_test.py` | New smoke script — 4 scenarios |

---
