# StudyMind

> **Multi-agent AI learning assistant** — helps you master a technical framework (like PyTorch) before a deadline.

StudyMind is like having a personal AI tutor that:
- Reads official documentation for you (RAG pipeline)
- Builds a day-by-day study plan based on your deadline
- Generates mind maps, concept cards, and multiple-choice questions
- Tracks your progress and adjusts the plan as you go

All through a simple chat interface.

---

## How it works (the big picture)

```
You (chat) → OrchestratorAgent → decides what you need
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
  SchedulerAgent  AnalyzerAgent  GeneratorAgent
  (study plan)    (find docs)    (mindmaps, MCQs)
        │           │           │
        └───────────┼───────────┘
                    ▼
            Progress Tracker
         (how well are you doing?)
```

| Agent | What it does |
|---|---|
| **OrchestratorAgent** | The "boss" — reads your message, figures out what you want, and routes it to the right agent |
| **SchedulerAgent** | Creates a deterministic study plan based on your exam date and available time |
| **AnalyzerAgent** | Searches the ingested documentation to find relevant explanations |
| **GeneratorAgent** | Produces mind maps, concept summary cards, and practice MCQs |
| **Progress Tracker** | Analyzes your MCQ results to find weak areas and track your study streak |

---

## Orchestrator — deep dive

The Orchestrator is the **single entry point** for every user message. Nothing else talks to the user directly — the frontend always calls `OrchestratorAgent.run(...)` and the Orchestrator decides what happens next.

### Where the code lives

| Component | File |
|---|---|
| **Agent class** | `src/studymind/agents/orchestrator.py` |
| **Intent enum** | `src/studymind/core/schemas.py` (`UserIntent`) |
| **Response schema** | `src/studymind/core/schemas.py` (`OrchestratorResponse`) |
| **Exam command parser** | `src/studymind/core/exam_parser.py` |

It is a regular `BaseAgent` like the others, but it owns the **other agents** as instance attributes (`self.analyzer`, `self.generator`, `self.scheduler`) so it can call them.

---

### Input / output

**Input:** `run(user_message: str, session: SessionState) -> OrchestratorResponse`

- `user_message` — raw text the user just typed.
- `session` — the same `SessionState` everyone else uses (framework, deadline, topics_covered, exam_registry, conversation_history, ...).

**Output:** an `OrchestratorResponse` Pydantic object with **exactly one primary payload field set** depending on the intent:

```
OrchestratorResponse
├── intent: UserIntent        # which branch ran (or UNKNOWN)
├── message: str              # markdown text shown directly in the chat
└── one of:
    ├── mindmap: MindMapOutput            (GENERATE_MINDMAP)
    ├── concept_card: ConceptCard         (EXPLAIN_CONCEPT)
    ├── learning_plan: LearningPlan       (SCHEDULE_SESSION)
    ├── progress_report: ProgressReport   (CHECK_PROGRESS)
    └── mcqs: list[...]                   (PRACTICE_MCQ — not wired yet)
```

`message` is always a **self-contained markdown string** the frontend can render as-is (no extra formatting needed). The structured payload (e.g. `learning_plan`) is included for when the frontend wants to do something fancier later.

---

### What happens inside `run()` — the flow chart

```
user message + session
        │
        ▼
┌──────────────────────────────────────────────────────┐
│ 1. classify_intent(user_message)  — hybrid pipeline  │
│                                                      │
│    a. _intent_cache hit?  ──► return cached intent   │
│    b. _keyword_classify() on lowercased text         │
│         (priority order; first match wins)           │
│         → if not UNKNOWN, cache + return             │
│    c. LLM fallback (single non-streaming call)       │
│         → controlled by ORCHESTRATOR_LLM_FALLBACK    │
│         → exception or garbage   ──► UNKNOWN         │
│         → cache + return                             │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│ 2. session.is_ready_for_intent(intent)?              │
│    Onboarding gate — needs framework + deadline      │
│    for most intents. Exam-registry intents are       │
│    allowed even before onboarding.                   │
│                                                      │
│    NOT READY ──► return "please complete onboarding" │
└──────────────────────────────────────────────────────┘
        │ ready
        ▼
┌──────────────────────────────────────────────────────┐
│ 3. Route by intent (try/except wraps everything)     │
│                                                      │
│  GET_OVERVIEW       → Analyzer → summary             │
│  GENERATE_MINDMAP   → Analyzer → Generator → mindmap │
│  EXPLAIN_CONCEPT    → Analyzer → Generator → card    │
│  SCHEDULE_SESSION   → Scheduler → markdown table     │
│  CHECK_PROGRESS     → progress_tracker → markdown    │
│  REGISTER_EXAM      → exam_parser → session.add_exam │
│  LIST_EXAMS         → session.list_exams → table     │
│  REMOVE_EXAM        → exam_parser → session.remove   │
│  PRACTICE_MCQ       → Analyzer → Generator → MCQs    │
│  UNKNOWN            → _conversational_fallback()     │
│                       (friendly LLM reply, or static │
│                        message if no LLM available)  │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│ 4. session.add_conversation_turn(...)                │
│    Stores a COMPACT summary for artefact intents     │
│    (plans, reports, exam tables) so the chat history │
│    stays small. Full markdown is still in            │
│    response.message for the current render.          │
└──────────────────────────────────────────────────────┘
        │
        ▼
OrchestratorResponse(intent=..., message=..., <payload>)
```

---

### How `classify_intent` works (hybrid pipeline)

Classification is a **three-tier funnel** that balances speed, cost, and naturalness. Each tier is tried in order; the first one that produces a non-UNKNOWN answer wins.

**Tier 1 — Cache lookup.** Normalised cache key (`user_message.strip().lower()`) is checked against `self._intent_cache`. Same message in the same session = zero compute. Soft cap at 256 entries to bound memory.

**Tier 2 — Keyword fast-path (`_keyword_classify`).** Pure substring matching on the lowercased text, checked in priority order:

```
1. "register exam"                                → REGISTER_EXAM
2. "remove exam" | "delete exam"                  → REMOVE_EXAM
3. "list exams" | "show exams" | "my exams" ...   → LIST_EXAMS
4. "mindmap" | "mind map" | "mermaid"             → GENERATE_MINDMAP
5. "mcq" | "quiz" | "practice question"           → PRACTICE_MCQ
6. "explain" | "what is" | "how does"             → EXPLAIN_CONCEPT
7. "progress" | "weak area" | "how am i doing"    → CHECK_PROGRESS
8. "schedule" | "plan" | "deadline" | ...         → SCHEDULE_SESSION
9. "overview" | "summary" | "big picture"         → GET_OVERVIEW
10. anything else                                 → UNKNOWN (escalate to tier 3)
```

Order matters: exam-registry intents are checked first so that a message like *"register exam: ML, date: ..."* doesn't accidentally match the broader `"schedule"` keyword later. Covers the common 95% of inputs instantly with zero API cost.

**Tier 3 — LLM fallback (`_llm_classify`).** Only invoked when both the cache and keywords return UNKNOWN, and `ORCHESTRATOR_LLM_FALLBACK=true` (default). Sends a tightly-scoped classification prompt (`ORCHESTRATOR_SYSTEM` in `prompts/orchestrator.py`) to the LLM and parses a single-token reply into one of:

```
get_overview | generate_mindmap | explain_concept | practice_mcq |
check_progress | schedule_session | list_exams | unknown
```

Notes:
- `REGISTER_EXAM` and `REMOVE_EXAM` are **deliberately excluded** because they need structured payloads parsed from the message body (subject, date, topics) — letting the LLM "almost match" them would skip the parser and corrupt state.
- Any exception (network error, malformed reply, unknown intent string) falls back to UNKNOWN. The frontend never crashes because of the classifier.
- The kill-switch (`ORCHESTRATOR_LLM_FALLBACK=false` in `.env`) reverts the agent to a pure keyword classifier — useful for offline demos and tests.

**Conversational fallback for UNKNOWN intents.** When everything above resolves to UNKNOWN, the orchestrator calls `_conversational_fallback()` instead of returning a static "could not classify" message. This sends a friendly system prompt (`CONVERSATIONAL_FALLBACK_SYSTEM`) plus the user's text and current framework to the LLM, capped at 500 characters and cached in `_fallback_cache` (soft cap 64). The user gets a natural reply to *"hello"*, *"who are you"*, or *"what can you do"* with a gentle nudge toward StudyMind's features. If the LLM is unavailable or errors, the orchestrator falls back to the static message — never a crash.

**Cost model.** First UNKNOWN message in a session costs 2 LLM calls (one classify, one reply). Repeated identical messages cost 0 thanks to both caches. Clear-intent messages like *"show my schedule"* never touch the LLM at all.

---

### The Analyzer → Generator handoff (mindmap / concept card)

For mindmaps and concept cards the Orchestrator does a **two-step chain** instead of routing to a single agent:

```
user query
    │
    ▼
Analyzer.run(query, session, intent=...)
    │
    │   Returns AnalyzerOutput with:
    │     - topic (canonical name)
    │     - summary (level-calibrated)
    │     - source_chunks (cited RAG context)
    │     - is_in_scope (bool)
    │
    ▼
is_in_scope == False?
    ├── YES ──► return analyzer.summary as the reply (off-topic message)
    │
    └── NO  ──► session.update_topics_covered(topic)
                │
                ▼
                Generator.generate_mindmap(analysed)   OR
                Generator.generate_concept_card(query, analysed)
                │
                ▼
                wrap result in OrchestratorResponse
```

Two things to notice:

- The Analyzer is **read-only** on `SessionState`. The Orchestrator is the only place that calls `session.update_topics_covered(...)`, which keeps mutation in one well-defined spot.
- The off-topic short-circuit prevents wasting an LLM call (the Generator would have nothing useful to build from anyway).

---

### Why compact summaries get stored in chat history

After every turn the Orchestrator calls `session.add_conversation_turn(user_message, history_message, intent)`. For most intents `history_message` is just `response.message`, but for **artefact intents** (`SCHEDULE_SESSION`, `CHECK_PROGRESS`, `LIST_EXAMS`) the full markdown can be hundreds of lines (a 30-day plan table). Storing that verbatim would balloon the chat history that later LLM calls re-read as context.

So the Orchestrator builds a one-line summary instead:

```
SCHEDULE_SESSION  →  "📅 Generated a learning plan with 14 session(s)."
CHECK_PROGRESS    →  "📊 Progress: 35% complete, streak 3 day(s), 2 weak area(s)."
LIST_EXAMS        →  "📆 Your registered exams"  (first line only)
```

The full markdown still goes to the **frontend** for the current render. Only the stored chat history is the compact version.

---

## Scheduler & Progress Tracker — deep dive

These are the two components that turn the chat from "a Q&A bot" into "a study coach".

### Where the code lives

They are **not both agents**. Important distinction:

| Component | Type | File |
|---|---|---|
| **Scheduler** | Agent class (`SchedulerAgent`) | `src/studymind/agents/scheduler.py` |
| **Progress Tracker** | Module of pure functions (no class) | `src/studymind/core/progress.py` |

The Scheduler lives in `agents/` because it follows the `BaseAgent.run()` contract and may call the LLM in the future for a "polish" step. The Progress Tracker is just data-in → data-out with no LLM call, so plain functions are simpler than a class.

Both are invoked by the **Orchestrator** when the user's intent is `SCHEDULE_SESSION` or `CHECK_PROGRESS`.

---

### 1. Scheduler — input / output

**Input:** one `SessionState` object containing:

- `framework` — e.g. `"pytorch"`
- `deadline` — a `date` for overall mastery
- `topics_covered` — list of topic strings the learner already studied
- `performance` — `{topic: TopicPerformance(attempts, correct, last_attempted)}` used to derive weak areas
- `exam_registry` — list of `ExamEntry(subject, exam_date, topics)`

**Output:** a `LearningPlan` Pydantic object:

```
LearningPlan
├── sessions: list[ScheduledSession]      # the actual schedule
│   └── each has: session_date, topic, activity_type, estimated_duration_min
└── weak_areas_prioritised: list[str]     # weak topics surfaced to the user
```

A second helper, `format_plan_as_markdown(plan, session)`, turns this object into a markdown table for display in the chat.

### What happens inside `SchedulerAgent.run()`

```
SessionState
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 1. _compute_horizon()                                 │
│    = min(session.deadline, next exam date)            │
│    → "how many days do we have?"                      │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 2. _collect_topic_universe()                          │
│    = framework topics (from RAG)                      │
│      + custom topics from exam_registry               │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 3. Classify topics                                    │
│    new   = in universe, not covered, not weak         │
│    weak  = from session.get_weak_areas()              │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 4. Add sessions to the plan                           │
│                                                       │
│    a. one new topic per day (STUDY, 30 min)           │
│       + its Ebbinghaus reviews at +1, +3, +7, +30 days│
│                                                       │
│    b. weak topics: REVIEW at today +0, +2, +5         │
│                                                       │
│    c. exam day - 1: RECAP each exam topic (45 min)    │
│                                                       │
│    d. horizon - 1: final RECAP of top 3 weak areas    │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 5. _dedupe_sessions() + sort by date                  │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 6. (optional) _polish_with_llm() — currently a no-op  │
└───────────────────────────────────────────────────────┘
    │
    ▼
LearningPlan(sessions=[...], weak_areas_prioritised=[...])
```

The whole algorithm is **deterministic** — no LLM call is needed for a valid plan. The "Ebbinghaus" idea (reviews at +1, +3, +7, +30 days) is just a list of offsets in `SchedulerConfig`.

---

### 2. Progress Tracker — input / output

**Input:** `build_report(session: SessionState, today: date | None = None)` — same `SessionState`, plus an optional `today` override (useful in tests).

**Output:** a `ProgressReport` Pydantic object:

```
ProgressReport
├── total_topics              # how many in the catalog
├── topics_covered            # how many the user studied
├── completion_percentage     # = topics_covered / total_topics * 100
├── weak_areas: list[str]     # score < 0.6 with ≥ 2 attempts
├── strong_areas: list[str]   # score ≥ 0.8 with ≥ 2 attempts
├── study_streak: int         # consecutive active days
├── days_until_deadline: int  # or None
├── next_exam: ExamEntry      # or None
└── recommendation: str       # one-line next-step text
```

Plus a markdown renderer: `format_report_as_markdown(report, session)`.

### What happens inside `build_report()`

```
SessionState
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 1. Completion %                                       │
│    total = len(get_framework_topics(framework))       │
│    covered = len(session.topics_covered)              │
│    → completion_pct = covered / total * 100           │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 2. Classify topics by performance                     │
│    weak_areas   = session.get_weak_areas()            │
│                   (score < 0.6, attempts ≥ 2)         │
│    strong_areas = _strong_areas(session)              │
│                   (score ≥ 0.8, attempts ≥ 2)         │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 3. _compute_streak()                                  │
│    walk backwards through session.activity_dates      │
│    starting today (or yesterday for grace)            │
│    until the chain breaks                             │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 4. Time-aware fields                                  │
│    days_until_deadline = session.deadline - today     │
│    next_exam           = session.get_next_exam()      │
└───────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────┐
│ 5. _build_recommendation() — template-based           │
│    Priority order:                                    │
│      a. not onboarded? → ask for framework/deadline   │
│      b. exam in ≤ 7 days? → recap exam topics         │
│      c. has weak areas? → focus on weakest            │
│      d. no topics covered? → welcome message          │
│      e. streak == 0? → study to keep streak alive     │
│      f. streak ≥ 3?  → encourage the streak           │
│      g. default → "you've covered X topics..."        │
└───────────────────────────────────────────────────────┘
    │
    ▼
ProgressReport(...)
```

No LLM calls here at all. Pure computation over `SessionState`.

---

### Side-by-side summary

| | **Scheduler** | **Progress Tracker** |
|---|---|---|
| **Type** | Agent class (`SchedulerAgent.run`) | Module functions (`build_report`) |
| **Input** | `SessionState` | `SessionState` (+ optional `today`) |
| **Primary output** | `LearningPlan` (list of dated `ScheduledSession`s) | `ProgressReport` (numbers + text) |
| **Markdown helper** | `format_plan_as_markdown(plan, session)` | `format_report_as_markdown(report, session)` |
| **LLM usage** | Optional polish step (currently no-op) | None |
| **Deterministic?** | Yes | Yes |
| **User intent that triggers it** | `SCHEDULE_SESSION` | `CHECK_PROGRESS` |
| **Reads from session** | `framework`, `deadline`, `topics_covered`, `performance`, `exam_registry` | All of the above + `activity_dates` |
| **Writes to session** | Nothing (pure) | Nothing (pure) |

Both are **pure consumers** of `SessionState` — they read but never mutate it. Mutation (e.g. `update_topics_covered`, `record_mcq_result`) happens elsewhere in the orchestrator and `SessionState` helpers, which keeps these two simple and easy to test.

---

### Does the Progress Tracker save anything? — **No.**

Every function in `core/progress.py` only **reads** from `SessionState` and returns a fresh `ProgressReport`. Nothing is written to disk. Nothing is cached.

```
Progress Tracker is a pure function:
SessionState (in memory)  ──►  build_report()  ──►  ProgressReport
                                  ▲
                                  │  no I/O, no DB, no file write
```

The Progress Tracker has no memory of its own. It just computes numbers from whatever state is currently in `SessionState`.

### So where does the "memory" live? — In `SessionState`

The chat history, topics covered, MCQ scores, activity dates, exam registry — they all live as fields on **one `SessionState` object**. That object is held in **Chainlit's per-tab session storage** (`cl.user_session`), set in `app.py:on_chat_start`:

```python
@cl.on_chat_start
async def on_chat_start():
    # TODO: Implement chat session persistence
    session_state = SessionState()   # ← brand new, empty
    cl.user_session.set("session_state", session_state)
```

That `# TODO: Implement chat session persistence` line is the smoking gun.

### Will it remember next time you run the app? — **No (not yet).**

Flow chart of what happens when you close and reopen the chat:

```
USER ACTION                       WHAT HAPPENS
───────────────────────────────   ───────────────────────────────────
1. open chat                  ──► on_chat_start() runs
                                  └► SessionState()  ← brand new, empty

2. study Tensors, score 80%   ──► session.performance["Tensors"] updated
                                  ALL IN MEMORY ONLY

3. close browser tab          ──► Chainlit drops cl.user_session
                                  Python garbage-collects SessionState
                                  ✗ all progress gone

4. reopen chat next day       ──► on_chat_start() runs AGAIN
                                  └► SessionState()  ← brand new, empty
                                  ✗ no memory of yesterday's study
```

The machinery to fix this is **already written** — `SessionState.save(path)` and `SessionState.load(path)` exist (they JSON-serialise the whole state). They're just **never called from the chat lifecycle** yet; only the tests use them.

To turn on persistence, two small changes in `app.py` would be enough:

```
on_chat_start  →  try SessionState.load(path); fall back to SessionState()
on_message     →  after orchestrator.run(), call session_state.save(path)
```

Once wired up:
- Topics studied yesterday still count toward the streak today.
- Registered exams survive a page reload.
- Progress % keeps growing across sessions.

---

## Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| Packaging | `hatchling` + `pyproject.toml` |
| LLM providers | Anthropic Claude, OpenAI, Ollama (local/cloud), Google Gemini |
| Frontend | [Chainlit](https://chainlit.io/) (chat UI) |
| RAG pipeline | LangChain, ChromaDB / FAISS |
| Embeddings | `BAAI/bge-small-en-v1.5` |
| Testing | pytest, ruff, mypy, pre-commit |

---

## Project structure

```
Group-2/
├── src/studymind/
│   ├── agents/          # All agents (orchestrator, scheduler, analyzer, generator)
│   ├── core/            # Config, schemas, session state, LLM client, progress tracker
│   ├── frontend/        # Chainlit app (chat UI, onboarding, dashboard)
│   ├── rag/             # Ingestion pipeline, vector store, retriever, embeddings
│   └── prompts/         # Jinja2 prompt templates
├── tests/
│   ├── unit/            # Fast tests, no API keys needed
│   └── integration/     # Tests that need real API keys
├── docs/                # Planning docs and architecture notes
├── scripts/             # Utility scripts (e.g., PDF extraction)
├── data/                # Vector database storage
├── CICD/                # Docker, CI/CD pipeline configs
├── pyproject.toml       # Project metadata and dependencies
├── Makefile             # Shortcut commands
└── .env.example         # Template for your API keys and settings
```

---

## Getting started

### 1. Prerequisites

- Python 3.11 or higher
- An API key for at least one LLM provider (Anthropic recommended)

### 2. Clone and install

```bash
git clone <repo-url>
cd Group-2
pip install -e ".[dev]"
```

### 3. Set up your environment

```bash
cp .env.example .env
```

Then edit `.env` and fill in your API key:

```
ANTHROPIC_API_KEY=sk-ant-your-key-here
LLM_PROVIDER=anthropic
```

### 4. Ingest documentation (RAG)

This downloads/scrapes PyTorch docs, chunks them, and stores them in a vector database:

```bash
make ingest
```

### 5. Run the app

```bash
make run
```

This starts the Chainlit server. Open the URL shown in your terminal (usually `http://localhost:8000`).

---

## LLM setup — pick one of three paths

The project doesn't care **where** the LLM runs, only that something speaks the right protocol. You have three setup paths, ordered from easiest to most involved:

| Path | Best for | Cost | Speed |
|---|---|---|---|
| **A. Cloud API** | Quick start, demos, no GPU needed | Pay per token | Fast |
| **B. Local Ollama** | Free local development, no internet | Free | Limited by your laptop |
| **C. Remote inference server** | Bigger models, team's shared GPU box | Free if box exists | Fast (LAN) |

All three plug into the same code. You only change `.env`.

### How the wiring works (same for all paths)

Two files control every LLM choice:

| File | Role |
|---|---|
| `src/studymind/core/config.py` | Reads `.env` and exposes `settings.llm_provider` / `settings.llm_model` |
| `src/studymind/core/llm_client.py` | `StudyMindLLMClient` builds the right SDK client based on `settings` |

```
.env  ──read by──► config.py.Settings ──used by──► StudyMindLLMClient ──► Anthropic / OpenAI / Gemini / Ollama SDK
```

The five accepted values for `LLM_PROVIDER`:

| `LLM_PROVIDER` | Talks to | Needs API key? |
|---|---|---|
| `anthropic` | Claude (cloud) | `ANTHROPIC_API_KEY` |
| `openai` | OpenAI (cloud) | `OPENAI_API_KEY` |
| `google` | Gemini (cloud) | `GEMINI_API_KEY` |
| `ollama-local` | Ollama on `localhost:11434` | No |
| `ollama-cloud` | ollama.com hosted models | `OLLAMA_API_KEY` |

---

### Path A — Cloud API (easiest, ~2 minutes)

You don't run any model yourself. You just hand the project an API key and it calls the provider over the internet.

**Step 1. Get an API key** from one of:

- Anthropic: https://console.anthropic.com/
- OpenAI: https://platform.openai.com/api-keys
- Google AI Studio: https://aistudio.google.com/

**Step 2. Configure `.env`** (pick one provider):

```bash
# Anthropic Claude (recommended for this project)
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

**Step 3. Install Python dependencies and run:**

```bash
pip install -e ".[dev]"
make ingest    # first time only — builds the vector database
make run
```

**Pros:** zero local setup, fastest for demos.
**Cons:** costs money per call, requires internet, vendor lock-in for that session.

---

### Path B — Local Ollama on your own computer (free, ~15 minutes)

You run the model on your own laptop. Best when you're iterating offline.

**Step 1. Install Ollama** (Mac/Linux):

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

On Windows, download the installer from https://ollama.com/download.

**Step 2. Pull a model that fits your laptop:**

```bash
ollama pull qwen3:8b
```

`qwen3:8b` is the recommended Mac-friendly default — about 5 GB on disk, runs on 16 GB RAM. If your machine is older, try `llama3.2:3b` instead.

**Step 3. Verify Ollama is running:**

```bash
ollama run qwen3:8b
# Type "hello" — if it replies, type /bye to exit.
```

Ollama listens on `http://localhost:11434` automatically in the background.

**Step 4. Configure `.env`:**

```bash
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3:8b
```

No API key needed.

**Step 5. Run the project:**

```bash
pip install -e ".[dev]"
make ingest    # first time only
make run
```

**Pros:** free, works offline, your data never leaves your machine.
**Cons:** slower than cloud for big prompts, model size limited by your RAM/VRAM.

---

### Path C — Remote inference server (bigger models, no cloud bill)

Someone on the team (or your own server) runs Ollama on a more powerful machine on your LAN — typically a GPU workstation. Your laptop talks to it over SSH. The detailed plan with our team's specific machine lives in `DGX_OLLAMA_SETUP_PLAN.md`; the section below is the **generic** team-friendly version.

This setup needs **two machines**: the *server* (the powerful one with the GPU) and the *client* (your laptop).

#### Why this works without changing the code

The Ollama client in `src/studymind/core/llm_client.py:485` is hardcoded to `http://localhost:11434`. We use an **SSH tunnel** so that "localhost on my laptop" actually means "the remote server's port 11434". The code thinks it's running locally; the inference happens remotely.

```
┌──────────────────┐       SSH tunnel        ┌──────────────────┐
│   Your laptop    │ ──────────────────────► │  Remote server   │
│                  │                          │                  │
│ localhost:11434  │ ── forwards traffic ──► │  Ollama :11434   │
│ (the code talks  │                          │  (real model)    │
│  to this)        │                          │                  │
└──────────────────┘                          └──────────────────┘
```

#### Phase 1 — On the remote server (one-time setup)

**Step 1. SSH in:**

```bash
ssh <user>@<remote-host>
```

**Step 2. Install Ollama on the server:**

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**Step 3. Pull a bigger model** that the server can handle (depends on its VRAM):

```bash
ollama pull qwen3.6:27b      # needs ~24 GB VRAM
# or smaller:
ollama pull qwen3:8b         # needs ~6 GB VRAM
```

**Step 4. Start Ollama bound to all network interfaces:**

```bash
OLLAMA_HOST=0.0.0.0:11434 \
OLLAMA_NUM_PARALLEL=2 \
OLLAMA_KEEP_ALIVE=6m \
ollama serve
```

The `OLLAMA_HOST=0.0.0.0` part is critical. Default is `127.0.0.1` which would block remote connections. Leave this terminal running (or wrap in `tmux` / `systemd` for a persistent setup).

**Step 5. Verify the server is healthy** (in a second SSH session):

```bash
curl http://localhost:11434/api/version
# {"version":"0.x.y"}
```

#### Phase 2 — On your laptop (every time you want to use the server)

**Step 6. Open the SSH tunnel:**

```bash
ssh -N -L 11434:localhost:11434 <user>@<remote-host>
```

What this does:

- `-L 11434:localhost:11434` — forward laptop's port 11434 to the server's port 11434.
- `-N` — don't open a shell, just keep the tunnel alive.

Leave this terminal running while you work. Close it to "disconnect" from the remote server.

**Step 7. Verify the tunnel:**

```bash
curl http://localhost:11434/api/version
# Same {"version":"..."} as on the server
```

If you see *Connection refused*, the tunnel isn't running — re-run Step 6.

**Step 8. Configure `.env`** on your laptop:

```bash
LLM_PROVIDER=ollama-local
LLM_MODEL=qwen3.6:27b
# (whichever model you pulled in Step 3)
```

Note: `LLM_PROVIDER=ollama-local` is correct here even though the model lives on the remote machine — the code only sees `localhost:11434`, the tunnel does the rest.

**Step 9. Run the project:**

```bash
pip install -e ".[dev]"
make ingest    # first time only
make run
```

**Pros:** big models without cloud cost, fast on a LAN, your data stays inside the team network.
**Cons:** depends on the server being up; needs an SSH tunnel running locally during work.

#### Daily workflow after first-time setup

Three terminals, in order:

```
Terminal 1 (server, persistent):  ollama serve   (in tmux / systemd)
Terminal 2 (laptop, on demand):   ssh -N -L 11434:localhost:11434 user@server
Terminal 3 (laptop, on demand):   make run
```

Stop work: close terminals 2 and 3. The server keeps the model warm for next time.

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

All other `.env` values (chunk size, retriever top-k, vector store path, ...) have sensible defaults — don't touch them for a first run.

### Troubleshooting cheat sheet

| Symptom | Likely cause | Fix |
|---|---|---|
| `make run` errors about API key | Missing/wrong `_API_KEY` for the provider you set | Check `.env`; key must match provider |
| `Connection refused` to `localhost:11434` (Path B) | Ollama not running | `ollama serve &` or open the Ollama app |
| `Connection refused` to `localhost:11434` (Path C) | SSH tunnel not running | Re-run the `ssh -N -L ...` command |
| `model not found` | Model not pulled on the host where Ollama runs | `ollama pull <model>` on that host |
| First reply is super slow, second is fast | Cold model load | Normal — model stays warm via `OLLAMA_KEEP_ALIVE` |
| Path C tunnel keeps dropping | Wi-Fi sleep / NAT timeouts | Use `autossh -M 0 -N -L 11434:localhost:11434 ...` |

---

## Common commands

| Command | What it does |
|---|---|
| `make run` | Start the chat app |
| `make test` | Run unit tests |
| `make test-all` | Run all tests (unit + integration) |
| `make ingest` | Rebuild the vector database from docs |
| `make lint` | Check code style with ruff |
| `make format` | Auto-format code with ruff |
| `make typecheck` | Run mypy type checker |

---

## Configuration (key `.env` settings)

| Variable | What it controls | Example |
|---|---|---|
| `LLM_PROVIDER` | Which LLM to use | `anthropic`, `openai`, `ollama-local`, `google` |
| `LLM_MODEL` | Specific model name | `claude-sonnet-4-20250514` |
| `VECTOR_STORE_BACKEND` | Vector database | `chroma` or `faiss` |
| `CHUNK_SIZE` | How big each doc chunk is (tokens) | `450` |
| `RETRIEVER_TOP_K` | How many chunks to fetch per query | `5` |

See `.env.example` for all available options.

---

## Team

| Member | Main responsibility |
|---|---|
| Robin Girardin | `core/`, `frontend/`, `agents/base.py` |
| Andrin Kohler | `rag/`, `agents/analyzer.py` |
| Semrawit Haile | `agents/generator.py` |
| Dongyuan Gao | `agents/orchestrator.py`, `agents/scheduler.py` |

---

## Current state (MVP)

- **OrchestratorAgent** — fully implemented, keyword-based intent routing
- **SchedulerAgent** — deterministic scheduling with exam registry
- **Progress Tracker** — analysis layer on session state (weak areas, streaks)
- **AnalyzerAgent** — stub (raises `NotImplementedError`)
- **GeneratorAgent** — stub (raises `NotImplementedError`)
- **Frontend** — Chainlit app with onboarding flow
- **RAG pipeline** — ingestion and retrieval working
