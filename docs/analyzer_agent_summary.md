# Analyzer Agent — Implementation Summary (SM-012)

**Owner:** Andrin Kohler
**Branch:** `feature/analyzer_agent`
**Status:** Implemented and tested

This document describes the complete implementation of the `AnalyzerAgent`, the
first agent invoked after the Orchestrator classifies user intent. It is the
single source of truth for how the Analyzer works, what files were modified,
and how teammates can integrate or extend it.

---

## Table of contents

1. [What the Analyzer does](#1-what-the-analyzer-does)
2. [End-to-end pipeline](#2-end-to-end-pipeline)
3. [The six requirements (in depth)](#3-the-six-requirements-in-depth)
4. [File-by-file changes](#4-file-by-file-changes)
5. [Configuration and environment variables](#5-configuration-and-environment-variables)
6. [How to use the Analyzer from your code](#6-how-to-use-the-analyzer-from-your-code)
7. [Testing](#7-testing)
8. [Known limitations and future work](#8-known-limitations-and-future-work)
9. [Quick reference for teammates](#9-quick-reference-for-teammates)

---

## 1. What the Analyzer does

The Analyzer turns a raw user question into a structured `AnalyzerOutput` that
the **Generator** (mind maps, concept cards) and **Orchestrator** (chat reply)
consume downstream.

```text
                    ┌─────────────────────┐
   user query  ──►  │   AnalyzerAgent     │  ──►  AnalyzerOutput
   + session        │                     │       (topic, summary,
   + intent         │  retrieves docs,    │        source_chunks,
                    │  picks topic,       │        is_in_scope,
                    │  writes summary     │        is_weak_area)
                    └─────────────────────┘
```

The Analyzer is **stateless** across calls. It reads from `SessionState` but
never mutates it — the Orchestrator is responsible for calling
`session.update_topics_covered()` with the returned canonical topic.

**Key inputs:**
- `query: str` — the raw user message
- `session: SessionState` — framework, target level, conversation history, weak areas
- `intent: AnalyzerIntent` — one of `GET_OVERVIEW`, `GENERATE_MINDMAP`, `EXPLAIN_CONCEPT`

**Key outputs (the `AnalyzerOutput` Pydantic model):**
- `topic: str` — canonical topic name (e.g. `"Autograd"`, `"nn.Module"`)
- `summary: str` — level- and intent-adapted natural-language summary
- `source_chunks: list[SourceChunk]` — cited documentation chunks with scores
- `is_in_scope: bool` — `False` if the query is off-topic (Orchestrator skips Generator)
- `intent: AnalyzerIntent` — echoed for downstream routing
- `is_weak_area: bool` — `True` if the topic is one the user is struggling with

---

## 2. End-to-end pipeline

```text
user query + session + intent
    │
    ├── (1a) _classify_query_breadth() ─► LLM: "broad" or "specific"?
    │
    ├── (1c) _is_followup() + _resolve_followup()
    │        (only if pronoun query AND no catalog token match)
    │
    ├── (2) Retrieval
    │       ├─ BROAD: _decompose_broad_query()
    │       │         → N sub-queries (LLM)
    │       │         → retrieve(top_k=3) per sub-query
    │       │         → drop sub-queries below threshold
    │       │         → min-max normalise scores
    │       │         → dedupe + merge by (source, section)
    │       └─ SPECIFIC: retrieve(_reformulate(query), return_scores=True)
    │
    ├── (3) Out-of-scope check
    │       if max(score) < threshold:
    │           short-circuit → AnalyzerOutput(is_in_scope=False, ...)
    │
    ├── (4) _canonicalize_topic()  (Req 5)
    │       BROAD: skipped → topic = session.framework
    │       SPECIFIC:
    │         stage 1: token-subset (chunk section ⊇ catalog entry tokens)
    │         stage 2: token-overlap (query ∩ catalog entry)
    │         stage 3: LLM fallback (closed multiple-choice over catalog)
    │
    ├── (5) Weak-area reinforcement                              (Req 6)
    │       if topic ∈ session.get_weak_areas():
    │           extra retrieve() → dedupe-merge into chunks
    │           is_weak_area = True
    │
    └── (6) _summarise()                                         (Req 3)
            level-conditioned system prompt
            + intent-specific user template
            + optional reinforcement note
            → AnalyzerOutput
```

---

## 3. The six requirements (in depth)

### Req 1 — Query preprocessing

Three behaviours bundled into the preprocessing step:

**(1a) Specific-query reformulation** — `_reformulate()` prefixes the query with
the framework name (e.g. `"PyTorch how does nn.Module work"`). BGE embeddings
are sensitive to that anchor; the prefix consistently improves retrieval recall
without any LLM call.

**(1b) Broad-query decomposition** — when the query asks for comprehensive
coverage ("give me an overview of PyTorch", "learn the fundamentals"), the
analyzer decomposes it into multiple focused sub-queries:

1. **LLM classifier** decides `broad` or `specific` (`_classify_query_breadth`)
   — initially this was a regex, but we switched to a pure LLM classifier
   because regex was brittle and required constant maintenance.
2. For broad queries, `_decompose_broad_query()` asks the LLM for
   `ANALYZER_SUBQUERY_COUNT` (default 4) sub-queries seeded with the
   framework's canonical topic list.
3. Each sub-query gets its own `retrieve(top_k=3, return_scores=True)` call.
4. Sub-queries below the out-of-scope threshold are dropped (their chunks would
   add noise).
5. Surviving chunks are **min-max normalised within each sub-query** before
   merging — cross-encoder scores are query-relative, so a raw 1.5 from
   query A is not comparable to a 1.5 from query B.
6. Merged chunks are deduplicated by `(source, section)` keeping the highest
   `norm_score`, then capped at `2 * RETRIEVER_TOP_K`.

**(1c) Conversation-history reformulation** — `_is_followup()` detects
pronoun queries like "explain it more deeply". To avoid false positives on
technical English ("tell me more about tensors"), we require:
- The query matches `FOLLOWUP_PATTERN` (it/this/that/more/deeper/again), AND
- The query shares NO tokens with the framework's topic catalog

If both conditions hold, `_resolve_followup()` calls the LLM with the last 2
conversation turns to produce a self-contained query.

### Req 2a — Reranker scores in retrieval results

The retriever already computes cross-encoder scores internally but used to
discard them before returning. We added a `return_scores: bool = False` kwarg
to `retrieve()`. When `True`, each returned dict gets an extra `score: float`
key. The Analyzer always calls with `return_scores=True`.

The trick is that the lost-in-the-middle reorder happens BEFORE the dicts are
built, which would lose the `(score, doc)` pairing. We solve this with an
`id(doc) → score` lookup map computed BEFORE the reorder, then read back AFTER.
Object identity is stable because the reorder returns the same `Document`
instances in a different order.

### Req 2b — Out-of-scope handling

After retrieval, if `max(score)` is below `OUT_OF_SCOPE_SCORE_THRESHOLD`
(default `-2.0`), the Analyzer short-circuits and returns
`AnalyzerOutput(is_in_scope=False, source_chunks=[], summary=OUT_OF_SCOPE_TEMPLATE)`.
No LLM summarisation call is made.

Important details:
- The check runs **before canonicalisation** — irrelevant chunks would waste
  an LLM call in the Stage 3 fallback and may match a spurious catalog entry.
- We use a `None`-safe max: `c.score or -inf` would treat a real score of
  `0.0` as missing (`0.0` is falsy in Python).
- If NO chunks have scores (test fixtures, legacy callers without
  `return_scores=True`), the check is skipped — `score is None` is treated as
  "no signal, assume in-scope".

The Orchestrator detects `is_in_scope=False` and short-circuits the Generator
(it would otherwise build a mind map from irrelevant chunks).

### Req 3 — Level- and intent-conditioned summarisation

The summarisation LLM call uses two dimensions of conditioning:

**(3a) Level-conditioned system prompt.** `ANALYZER_SYSTEM` has a
`{level_guidance}` slot filled from `LEVEL_GUIDANCE[session.target_level]`:

| Level         | Guidance |
|---------------|----------|
| `BEGINNER`    | Plain language, real-world analogies, avoid API names, prioritise WHY over HOW |
| `INTERMEDIATE`| Balance conceptual + concrete API names |
| `ADVANCED`    | Be technically precise, cite class/method names, skip motivational framing |

**(3b) Intent-conditioned user template.** `_select_template()` picks one of
three user prompts based on the requested intent:

| Intent             | Template                              | Output format |
|--------------------|---------------------------------------|---------------|
| `GET_OVERVIEW`     | `ANALYZER_USER_TEMPLATE_OVERVIEW`     | 4-6 sentence paragraph |
| `GENERATE_MINDMAP` | `ANALYZER_USER_TEMPLATE_MINDMAP`      | Nested Markdown bullets (root → 3-5 children → 1-2 leaves) |
| `EXPLAIN_CONCEPT`  | `ANALYZER_USER_TEMPLATE_CONCEPT_CARD` | 5 fixed sections: Definition / When to use / Key API / Code shape / Common pitfall |

**(3c) `covered_topics_block`** — every user template includes the learner's
already-studied topics ("The learner has already studied X, Y; assume
familiarity..."). Empty list collapses to "starting fresh".

### Req 4 — Schemas

Three schema changes power the rest of the work:

**`SourceChunk`** (new Pydantic model): one retrieved chunk with provenance
and relevance — `text`, `source`, `url`, `section`, `score: float | None`.

**`AnalyzerIntent`** (new type alias): a `Literal` restricting the intents the
Analyzer accepts to exactly three: `GET_OVERVIEW`, `GENERATE_MINDMAP`,
`EXPLAIN_CONCEPT`. Passing `UserIntent.REGISTER_EXAM` to `Analyzer.run()` is
now a type error caught by mypy and Pydantic, instead of a silent fall-through.

**`AnalyzerOutput`** (modified): three new fields (`is_in_scope`, `intent`,
`is_weak_area`) plus `source_chunks` now holds `list[SourceChunk]` instead of
`list[str]`. Citations were thrown away in the old shape.

### Req 5 — Topic canonicalisation

Three-stage cascade (cheapest first), implemented in `_canonicalize_topic()`:

**Stage 1: Token-subset matching.** For each of the top 3 chunks, check whether
any catalog entry's tokens are a subset of the chunk's section breadcrumb
tokens. Why subset and not equality? Section breadcrumbs are richer than
catalog names — `"torch.nn > Module"` (tokens: `{torch, nn, module}`) contains
the tokens of `"nn.Module"` (tokens: `{nn, module}`) as a subset.

**Stage 2: Token-overlap with catalog.** Take the maximum-overlap catalog entry
between the query's tokens and each catalog entry's tokens. Requires at least
one shared token.

**Stage 3: LLM fallback.** Ask the LLM to pick from the catalog as a closed
multiple-choice list (`CANONICALIZE_SYSTEM` + `CANONICALIZE_USER_TEMPLATE`).
Defensive parsing strips quotes/punctuation and case-insensitively matches
back into the catalog. If the LLM hallucinates a non-catalog name, we fall
back to the first catalog entry.

**Broad queries skip canonicalisation entirely** and set `topic = session.framework`
("PyTorch"). Why: by construction, broad queries span multiple topics. Forcing
them down to ONE catalog entry (which would be whatever section the first
chunk happens to live in) defeats the decomposition we just did. The framework
name is the right "generic anchor" for the summarisation prompt.

### Req 6 — Weak-area reinforcement

After canonicalisation, if `topic.lower()` is in
`{w.lower() for w in session.get_weak_areas()}`:

1. Extra `retrieve()` call with `top_k=ANALYZER_REINFORCEMENT_CHUNKS` (default 2)
   and a reinforcement query `f"{framework} {topic} fundamentals basics"`.
2. New chunks are dedupe-merged into `chunk_models` by `(source, section)`.
3. `is_weak_area=True` is propagated to `AnalyzerOutput`.
4. The summarisation system prompt is augmented with `REINFORCEMENT_NOTE`
   ("The learner is struggling with this topic; emphasise foundational
   concepts and revisit prerequisites").

Reinforcement retrieval is **best-effort** — it's wrapped in try/except
`RAGError` and never fails the main turn.

---

## 4. File-by-file changes

### 4.1 `src/studymind/core/schemas.py`

**Added:**

```python
class SourceChunk(BaseModel):
    """One retrieved documentation chunk with provenance and relevance."""
    text: str
    source: str             # filename, e.g. "nn.md"
    url: str                # original docs URL
    section: str            # breadcrumb, e.g. "torch.nn > Linear"
    score: float | None = None
```

```python
# Type alias: only these three intents are valid for AnalyzerAgent.run()
AnalyzerIntent: TypeAlias = Literal[
    UserIntent.GET_OVERVIEW,
    UserIntent.GENERATE_MINDMAP,
    UserIntent.EXPLAIN_CONCEPT,
]
```

**Modified `AnalyzerOutput`:**

```python
class AnalyzerOutput(BaseModel):
    topic: str
    summary: str
    source_chunks: list[SourceChunk] = Field(default_factory=list)  # was list[str]
    is_in_scope: bool = True                                         # NEW
    intent: AnalyzerIntent = UserIntent.GET_OVERVIEW                 # NEW
    is_weak_area: bool = False                                       # NEW
```

### 4.2 `src/studymind/core/config.py`

**Added new settings:**

```python
llm_provider: Literal[
    "anthropic", "openai", "ollama-local", "ollama-cloud", "google"
] = Field("anthropic", alias="LLM_PROVIDER")

out_of_scope_score_threshold: float = Field(
    -2.0, alias="OUT_OF_SCOPE_SCORE_THRESHOLD"
)
analyzer_subquery_count: int = Field(4, alias="ANALYZER_SUBQUERY_COUNT")
analyzer_reinforcement_chunks: int = Field(2, alias="ANALYZER_REINFORCEMENT_CHUNKS")
```

**Critical bug fix:** The `Settings` model uses `case_sensitive=True`, which
means Pydantic-Settings matches env var names verbatim. The existing
`llm_model` and `embedding_model` fields lacked aliases, so `LLM_MODEL=...`
and `EMBEDDING_MODEL=...` in `.env` were **silently ignored** and the defaults
were used. We added explicit aliases:

```python
llm_model: str = Field("gemini-2.5-flash-lite", alias="LLM_MODEL")
embedding_model: str = Field("BAAI/bge-small-en-v1.5", alias="EMBEDDING_MODEL")
```

This is important for the whole team — if you ever see "I changed `.env` but
the setting didn't update", check for missing aliases in `Settings`.

### 4.3 `src/studymind/rag/retriever.py`

**Added `return_scores: bool = False` parameter:**

```python
def retrieve(
    query: str,
    top_k: int | None = None,
    *,
    return_scores: bool = False,
) -> list[dict]:
    ...
    # 1. compute cross-encoder scores (existing)
    scores = reranker.predict([(query, doc.page_content) for doc in merged])
    ranked = sorted(zip(scores, merged), key=lambda x: x[0], reverse=True)[:effective_top_k]
    top_docs = [doc for _, doc in ranked]

    # 2. NEW: capture {id(doc): score} BEFORE the reorder loses pairing
    score_by_id = {id(doc): float(s) for s, doc in ranked}

    # 3. lost-in-the-middle reorder (existing, signature unchanged)
    reordered = _lost_in_middle_order(top_docs)

    # 4. Build output dicts; attach score if return_scores=True
    out = []
    for doc in reordered:
        chunk = {
            "text": doc.page_content,
            "source": doc.metadata.get("source", ""),
            "url": doc.metadata.get("url", ""),
            "section": doc.metadata.get("section", ""),
        }
        if return_scores:
            chunk["score"] = score_by_id[id(doc)]
        out.append(chunk)
    return out
```

Backward compatible — old callers (none yet, only tests) keep the four-key
dict shape.

### 4.4 `src/studymind/prompts/analyzer.py` (heavily extended)

New module-level constants:

- `LEVEL_GUIDANCE` — dict[ProficiencyLevel, str], 3 entries
- `ANALYZER_SYSTEM` — system prompt with `{level_guidance}` and `{reinforcement_note}` slots
- `REINFORCEMENT_NOTE` — string inserted when topic is a weak area
- `_USER_HEADER` — common preamble for the three user templates
- `ANALYZER_USER_TEMPLATE_OVERVIEW` — paragraph format
- `ANALYZER_USER_TEMPLATE_MINDMAP` — hierarchical bullet outline
- `ANALYZER_USER_TEMPLATE_CONCEPT_CARD` — 5 fixed sections
- `DECOMPOSE_SYSTEM` / `DECOMPOSE_USER_TEMPLATE` — broad-query decomposition
- `REFORMULATE_SYSTEM` / `REFORMULATE_USER_TEMPLATE` — follow-up resolution
- `CANONICALIZE_SYSTEM` / `CANONICALIZE_USER_TEMPLATE` — Stage 3 topic canonicalisation
- `CLASSIFY_SYSTEM` / `CLASSIFY_USER_TEMPLATE` — broad-vs-specific classifier (LLM-based)
- `OUT_OF_SCOPE_TEMPLATE` — verbatim user-facing message
- `FOLLOWUP_PATTERN` — `re.compile(r"\b(it|this|that|more|deeper|again)\b", re.IGNORECASE)`

**Note on classification:** earlier in development this used a `BROAD_QUERY_PATTERN`
regex with ~20 phrase patterns. We replaced it with an LLM call because regex
was brittle (missing paraphrases like "give me the big picture") and
high-maintenance. The current `_classify_query_breadth()` makes one extra LLM
call per Analyzer invocation but is robust to any phrasing.

### 4.5 `src/studymind/agents/analyzer.py` (full implementation)

The full agent (previously a `NotImplementedError` stub). The module exports
the `AnalyzerAgent` class and a module-private `_llm_call()` helper.

**The `_llm_call()` helper.** This is the only LLM primitive the Analyzer uses.
Key design choices:

1. **Provider-agnostic.** Reads `settings.llm_provider` and looks up the
   matching API key via `_API_KEY_FOR_PROVIDER` dict. Adding a new provider
   only requires one dict entry.
2. **Lazy import.** `StudyMindLLMClient` imports `ollama` at module top, an
   optional dep. We defer the `StudyMindLLMClient` import to call time so the
   analyzer module stays importable in environments without ollama (CI, unit
   tests with mocks). The Generator should adopt the same pattern.
3. **Stream-but-join.** `StudyMindLLMClient.chat(..., stream=False)` returns
   an iterable; we join the chunks into one string.

**Helper functions (in implementation order):**

| Function | Purpose |
|----------|---------|
| `_tokens(text)` | Lowercase word tokens for set-based matching |
| `_reformulate(query, session)` | Framework prefix for retrieval |
| `_is_followup(query, catalog)` | Pronoun + no catalog token → follow-up |
| `_classify_query_breadth(query)` | LLM: broad or specific? |
| `_format_history(session, n)` | Last n turns as text |
| `_resolve_followup(query, session)` | LLM rewrites pronoun query using history |
| `_decompose_broad_query(query, session)` | LLM emits N sub-queries seeded by catalog |
| `_normalise_scores(chunks)` | Min-max to [0,1] within one sub-query |
| `_retrieve_and_merge(sub_queries, session)` | Per-sub-query retrieve + dedupe-merge |
| `_canonicalize_topic(query, chunks, session)` | 3-stage cascade to catalog entry |
| `_select_template(intent)` | Pick OVERVIEW / MINDMAP / CONCEPT_CARD |
| `_format_chunks_for_prompt(chunks)` | Numbered chunk blocks for the LLM |
| `_format_covered_topics(session)` | "Already studied: ..." string |
| `_summarise(topic, chunks, session, intent, is_weak)` | Final LLM summarisation |

### 4.6 `src/studymind/agents/orchestrator.py`

Three call sites of `self.analyzer.run(user_message)` changed to pass `session`
and an explicit `intent`. Each in-scope intent that consumes Analyzer output
gets an `is_in_scope=False` short-circuit so the Generator isn't called on
irrelevant chunks:

```python
# GET_OVERVIEW
analysed = self.analyzer.run(user_message, session, intent=UserIntent.GET_OVERVIEW)
if analysed.is_in_scope:
    session.update_topics_covered(analysed.topic)
message = analysed.summary  # OUT_OF_SCOPE_TEMPLATE flows through here when off-topic

# GENERATE_MINDMAP
analysed = self.analyzer.run(user_message, session, intent=UserIntent.GENERATE_MINDMAP)
if not analysed.is_in_scope:
    response = OrchestratorResponse(intent=intent, message=analysed.summary)
else:
    session.update_topics_covered(analysed.topic)
    mindmap = self.generator.generate_mindmap(analysed)
    ...

# EXPLAIN_CONCEPT
analysed = self.analyzer.run(user_message, session, intent=UserIntent.EXPLAIN_CONCEPT)
if not analysed.is_in_scope:
    response = OrchestratorResponse(intent=intent, message=analysed.summary)
else:
    session.update_topics_covered(analysed.topic)
    card = self.generator.generate_concept_card(user_message, analysed)
    ...
```

The Orchestrator continues to be the only writer to `session.topics_covered`.

### 4.7 `tests/unit/test_analyzer.py`

Replaced the `assert True` stub with 10 real tests covering every branch.
All tests patch the Analyzer-local symbols directly:

- `studymind.agents.analyzer._llm_call`
- `studymind.agents.analyzer.retrieve`

This is the same pattern used in `test_generator.py`. The shared
`mock_llm_call` fixture in `conftest.py` is currently a no-op (it patches
`studymind.core.llm_client.llm_call`, which does not exist) — out of scope
for this ticket.

Tests written:
1. `test_analyzer_run_specific_query` — happy path, in-scope, canonical topic
2. `test_analyzer_run_out_of_scope` — short-circuit branch
3. `test_analyzer_run_treats_missing_scores_as_in_scope` — fixture without scores
4. `test_analyzer_run_broad_query_decomposes` — broad branch
5. `test_analyzer_run_followup_triggers_reformulation` — pronoun + history
6. `test_analyzer_run_weak_area_reinforcement` — extra retrieval branch
7. `test_analyzer_canonicalises_raw_query` — Stage 1 token-subset match
8. `test_analyzer_intent_changes_summarisation_template` — different prompts per intent
9. `test_analyzer_level_guidance_changes_system_prompt` — different system per level
10. `test_analyzer_out_of_scope_response_uses_template_text` — template verbatim

### 4.8 `scripts/smoke_analyzer.py` (new)

Manual smoke test against real services (LLM + vector store). Twelve scenarios:

| Scenario CLI key  | What it exercises |
|-------------------|-------------------|
| `specific`        | Happy path, single in-scope query |
| `broad`           | Decomposition path |
| `out-of-scope`    | Short-circuit branch |
| `level-compare`   | Same query at BEGINNER vs ADVANCED |
| `followup`        | Pronoun + conversation history |
| `messy-canon`     | "how does autograd actually work?" → "Autograd" |
| `informal`        | Colloquial phrasing robustness |
| `concept-card`    | EXPLAIN_CONCEPT template (5 sections) |
| `mindmap`         | GENERATE_MINDMAP template (outline) |
| `broad-mindmap`   | Broad + mind map interaction |
| `weak-area`       | Reinforcement branch |
| `short`           | Single-word query |

Run all scenarios:
```bash
python -m scripts.smoke_analyzer
```

Run one scenario:
```bash
python -m scripts.smoke_analyzer broad
```

---

## 5. Configuration and environment variables

New env variables (all optional with sensible defaults):

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `anthropic` | One of: `anthropic`, `openai`, `ollama-local`, `ollama-cloud`, `google` |
| `LLM_MODEL` | `gemini-2.5-flash-lite` | Model name passed to active provider |
| `OUT_OF_SCOPE_SCORE_THRESHOLD` | `-2.0` | Max reranker score below this → off-topic |
| `ANALYZER_SUBQUERY_COUNT` | `4` | Sub-queries to generate for broad queries |
| `ANALYZER_REINFORCEMENT_CHUNKS` | `2` | Extra chunks for weak-area reinforcement |

**Gotcha:** because the `Settings` model uses `case_sensitive=True`, every
field that needs to be overridden via `.env` must carry an explicit
`alias="UPPER_CASE_NAME"`. Adding a new field without an alias means the
`.env` value is silently ignored. We hit this with `LLM_MODEL` early on.

**Gotcha 2:** OS-level environment variables ALWAYS beat `.env` in
pydantic-settings. If you see your `.env` change "not taking effect", run:

```powershell
echo $env:LLM_MODEL          # PowerShell — show OS-level value
Remove-Item Env:LLM_MODEL    # remove it for the current shell
```

Or permanently:
```powershell
[Environment]::SetEnvironmentVariable("LLM_MODEL", $null, "User")
```

---

## 6. How to use the Analyzer from your code

### From the Orchestrator (existing integration)

```python
from studymind.agents.analyzer import AnalyzerAgent
from studymind.core.schemas import UserIntent

analyzer = AnalyzerAgent()
analysed = analyzer.run(
    user_message,
    session,
    intent=UserIntent.GENERATE_MINDMAP,   # or GET_OVERVIEW / EXPLAIN_CONCEPT
)

if not analysed.is_in_scope:
    # OUT_OF_SCOPE_TEMPLATE was already filled into analysed.summary;
    # show it directly to the user and DO NOT invoke the Generator.
    return analysed.summary

# Otherwise:
session.update_topics_covered(analysed.topic)
mindmap = generator.generate_mindmap(analysed)
```

### From the Generator (for Semrawit)

You receive an `AnalyzerOutput` and only need `analysed.topic` and
`analysed.summary`. The summary is already shaped for your intent:

- For `generate_mindmap()`, the summary is a Markdown bullet outline. Parse
  the bullets and convert to Mermaid `mindmap` syntax.
- For `generate_concept_card()`, the summary has the 5 fixed sections
  (`### Definition`, `### When to use`, `### Key API`, `### Code shape`,
  `### Common pitfall`). You can split on those headers and populate the
  `ConceptCard` fields directly.

You don't have to iterate `analysed.source_chunks` for the build, but the
frontend will likely render them as citations under the chat reply — keep
them on the response object.

### For the Frontend (for Robin)

Every chat reply now has rich citation data:

```python
for chunk in response.source_chunks:
    print(chunk.section)   # "torch.nn > Linear"
    print(chunk.source)    # "nn.md"
    print(chunk.url)       # "https://pytorch.org/docs/.../nn.html"
    print(chunk.score)     # 2.34 (cross-encoder logit; > 0 = good)
```

Render those as expandable footnotes under each reply.

### For the Scheduler / Progress Tracker (for Dongyuan)

The Analyzer reads `session.get_weak_areas()` to drive reinforcement, but it
does NOT update topic performance. That stays your responsibility — the
Analyzer is read-only with respect to `SessionState`.

If you want to tune which topics qualify as "weak", change the threshold in
`TopicPerformance.is_weak` and the Analyzer will pick it up automatically.

---

## 7. Testing

### Unit tests (no API keys needed)

```bash
pytest tests/unit/test_analyzer.py -v
```

All 10 tests should pass in <1 second. They patch `_llm_call` and `retrieve`
directly, so no network or LLM is touched.

If you add a new branch to `run()`, add a test that exercises it. The pattern
is:

```python
def test_my_new_branch(mocker, sample_session):
    mocker.patch(
        "studymind.agents.analyzer.retrieve",
        return_value=[_chunk("...", "torch.nn > Linear", score=2.0)],
    )
    mocker.patch(
        "studymind.agents.analyzer._llm_call",
        return_value="...",
    )
    agent = AnalyzerAgent()
    out = agent.run("...", sample_session)
    assert out.is_in_scope is True
    # ... your branch-specific assertions
```

### Smoke test (requires `.env` + vector store)

```bash
python -m scripts.smoke_analyzer            # all 12 scenarios
python -m scripts.smoke_analyzer broad      # just the broad scenario
```

Useful during development for eyeballing real outputs. Promote stable
scenarios to `tests/integration/test_analyzer.py` (still to be written).

### Integration tests

Not yet written. The plan is `tests/integration/test_analyzer.py` with
`@pytest.mark.integration`, asserting that `run("explain autograd", session)`
returns an in-scope output containing torch-autograd terminology against a
real vector store. Skipped by default; run with:

```bash
pytest -m integration tests/integration/test_analyzer.py -v
```

---

## 8. Known limitations and future work

### Limitations

1. **Topic catalog granularity.** The catalog now comes from raw section
   breadcrumbs in the vector store (~226 entries for PyTorch). That's great
   for sub-query seeding (lots of anchors) but too granular for
   canonicalisation (the catalog should ideally be ~20-30 first-level
   concepts). Consider adding a "rolled-up" view of the catalog.

2. **One extra LLM call per query for classification.** Every Analyzer
   invocation calls `_classify_query_breadth()` even for obviously specific
   queries. A hybrid approach (regex fast-path for obvious cases, LLM for the
   ambiguous middle) would save tokens at small complexity cost.

3. **`StudyMindLLMClient` imports ollama at module top.** This blocks tests
   that import the client when `ollama` isn't installed. The Analyzer dodges
   this with a lazy import; the Generator does not yet. Fix by lazy-importing
   provider SDKs in `core/llm_client.py`.

4. **Generator hardcodes `provider="openai"`.** It ignores
   `settings.llm_provider`. Should adopt the Analyzer's `_llm_call` pattern
   (provider-respecting + lazy import).

5. **`mock_llm_call` fixture is a silent no-op.** It patches a symbol that
   does not exist. Tests that rely on it pass for the wrong reasons. We
   patch `studymind.agents.analyzer._llm_call` directly instead.

6. **No streaming.** All LLM calls are `stream=False` and the full reply
   is held in memory. Fine for current sizes; revisit when long-context
   models or larger outputs become routine.

### Suggested next steps

- **Generator parity** with the Analyzer's provider-respecting `_llm_call`.
- **Concept-card implementation** — Analyzer already supplies the 5-section
  outline. Generator parses + populates `ConceptCard`.
- **Frontend citations** — render `source_chunks` as expandable footnotes.
- **Integration tests** for the Analyzer against the real vector store.
- **Hybrid breadth classifier** — regex fast-path + LLM fallback.
- **Rolled-up topic catalog** for canonicalisation (first-level concepts only).

---

## 9. Quick reference for teammates

### "How do I…"

| Task | Answer |
|------|--------|
| Call the Analyzer | `AnalyzerAgent().run(query, session, intent=...)` |
| Pick an intent | `GET_OVERVIEW` for chat, `GENERATE_MINDMAP`, `EXPLAIN_CONCEPT` |
| Get citations | `analysed.source_chunks` — each has `text`, `source`, `url`, `section`, `score` |
| Detect off-topic | `if not analysed.is_in_scope: return analysed.summary` |
| Detect weak areas | `if analysed.is_weak_area: ...` |
| Add a provider | Add to `settings.llm_provider` Literal + `_API_KEY_FOR_PROVIDER` dict |
| Add an intent | Extend `AnalyzerIntent` + add a template + extend `_select_template` |
| Run unit tests | `pytest tests/unit/test_analyzer.py -v` |
| Run a smoke scenario | `python -m scripts.smoke_analyzer <scenario_name>` |

### Files modified this session

| File | Change |
|------|--------|
| `src/studymind/core/schemas.py` | `SourceChunk`, `AnalyzerIntent`, updated `AnalyzerOutput` |
| `src/studymind/core/config.py` | New analyzer settings; bug fix: `alias=` on `llm_model` / `embedding_model` |
| `src/studymind/rag/retriever.py` | `return_scores: bool = False` kwarg |
| `src/studymind/prompts/analyzer.py` | 14 new constants (system / templates / patterns) |
| `src/studymind/agents/analyzer.py` | Full implementation + `_llm_call` helper |
| `src/studymind/agents/orchestrator.py` | Pass `session, intent=...` + `is_in_scope` short-circuits |
| `tests/unit/test_analyzer.py` | 10 real tests replacing the `assert True` stub |
| `scripts/smoke_analyzer.py` | New: 12-scenario manual smoke test |
| `.env.example` | New env variables documented |
| `CLAUDE.md` | Project-wide notes updated to reflect new behaviour |

---

If anything in this document is unclear or out of date, ping Andrin in the
group chat or open a GitHub discussion on the `feature/analyzer_agent` branch.
