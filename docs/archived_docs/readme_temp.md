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

## Code Choices Explained — Q&A Prep

This section explains **why** the code looks the way it does — useful for presentations, code reviews, and debugging. Each question is a real question someone might ask.

---

### Q: Why is the Orchestrator a "hybrid" classifier? Why not just ask the LLM every time?

**Short answer:** Speed and money. Keywords are free; LLM calls cost tokens and time.

**Analogy:** Imagine a restaurant.

- **Tier 1 (cache):** The waiter remembers you ordered the same thing yesterday — instant service.
- **Tier 2 (keywords):** You say "burger" — the kitchen knows what that means without calling the head chef.
- **Tier 3 (LLM):** You say "something light but filling, not too spicy, maybe with pickles" — now the head chef has to think.

In code:

```python
# Tier 1 — cache (zero cost)
if cache_key in self._intent_cache:
    return self._intent_cache[cache_key]

# Tier 2 — keywords (zero cost)
intent = self._keyword_classify(cache_key)
if intent != UserIntent.UNKNOWN:
    return intent

# Tier 3 — LLM (costs money)
return self._llm_classify(user_message)
```

**Why this order matters:** The cheap checks go first. If 95 % of users type clear commands like *"schedule"* or *"overview"*, they never touch the LLM. The LLM is a safety net for ambiguous phrasing, not the default.

---

### Q: Why move the conversational fallback from `route.py` (frontend) into the Orchestrator?

**Short answer:** Separation of concerns + testability.

**Before (frontend):**
```python
# route.py
else:
    sync_stream = client.chat(session.conversation_history)
    await stream_response(sync_to_async_gen(sync_stream))
```

Problems:
1. **Untestable.** `route.py` is a Chainlit file — it needs a running web server to execute.
2. **Non-deterministic.** The LLM saw the *entire chat history* and could say anything.
3. **Expensive.** Every "hello" triggered a full-context LLM call.

**After (orchestrator):**
```python
# orchestrator.py
else:
    if self.llm_client and settings.orchestrator_llm_fallback:
        message = self._conversational_fallback(user_message, session)
    else:
        message = _UNKNOWN_FALLBACK_MESSAGE
```

Benefits:
1. **Unit-testable.** Mock the LLM client, run `pytest`, get deterministic results.
2. **Bounded.** The fallback prompt caps the response at **500 characters** — no surprise wall-of-text.
3. **Cached.** The second "hello" costs **zero** LLM tokens.
4. **Consistent.** The user always gets a StudyMind-branded reply with a keyword guide, not a generic LLM ramble.

**The golden rule:** The frontend should be **dumb presentational**. It receives a `response.message` and renders it. The Orchestrator owns all business logic.

---

### Q: Why f-strings instead of `.format()` for the LLM prompts?

**Short answer:** `.format()` crashes when the user types curly braces.

**The bug:**

```python
# BEFORE — .format() (dangerous)
template = "User message: {user_message}"
template.format(user_message="What is {autograd}?")
# ❌ KeyError: 'autograd'
# Python sees {autograd} as an unsubstituted placeholder
```

```python
# AFTER — f-string (safe)
content = f"User message: {user_message}"
# ✅ Works fine. f-strings only resolve variables in scope,
#    not braces inside the user_message string.
```

**Why this matters:** Users type `{autograd}`, `{tensors}`, `{learning_rate}` all the time when talking about PyTorch. A formatting crash would silently degrade their experience to the static fallback message.

**Analogy:** `.format()` is like a Mad Libs game where every `{word}` in the story gets replaced. If the *user's* sentence accidentally contains `{something}`, the game breaks. An f-string is like reading the sentence aloud — it just says what's there.

---

### Q: Why two separate caches (`_intent_cache` and `_fallback_cache`)?

**Short answer:** They store different things for different reasons.

| Cache | Stores | Purpose | Soft cap |
|---|---|---|---|
| `_intent_cache` | `UserIntent` enum values | Skip re-classification | 256 |
| `_fallback_cache` | `str` (the actual reply text) | Skip re-generating the same fallback | 64 |

**Flow when the user types "hello":**

```
1. classify_intent("hello") → _keyword_classify returns UNKNOWN
2. _llm_classify → LLM says "unknown"
3. Store "hello" → UNKNOWN in _intent_cache
4. run() reaches else: → calls _conversational_fallback("hello", session)
5. _conversational_fallback → LLM generates "Hey there! I'm StudyMind AI..."
6. Store "hello" → "Hey there!..." in _fallback_cache
```

**Second "hello":**

```
1. classify_intent("hello") → _intent_cache hit → UNKNOWN (0 LLM calls)
2. _conversational_fallback → _fallback_cache hit → "Hey there!..." (0 LLM calls)
```

**Why separate soft caps?**

- `_intent_cache` stores tiny enum values (bytes) → can afford 256.
- `_fallback_cache` stores long strings (up to 500 chars) → 64 is enough.

**Why "soft" cap?** When the limit is exceeded, the cache `.clear()`'s entirely. This is simple and fast. A smarter LRU cache would evict the oldest entry, but `.clear()` avoids importing extra libraries and is perfectly fine for a per-session cache that rebuilds quickly.

---

### Q: Why cap the fallback response at 500 characters?

**Short answer:** Chat history bloat.

Every assistant reply gets stored in `session.conversation_history`. If the LLM rambles for 2000 characters, that bloats the context window for *every future message*. Capping at 500 keeps the conversation history small, which means:

1. **Faster LLM calls** — less text to re-read as context.
2. **Cheaper LLM calls** — most providers charge by token (character count).
3. **Better user experience** — short replies are actually more readable in chat.

The prompt already asks for "3 sentences max" — the 500-char cap is a **hard safety net** in case the LLM ignores the instruction.

---

### Q: Why is the Scheduler "deterministic" (no LLM)?

**Short answer:** Schedules must be reproducible and testable.

```python
# scheduler.py
for topic in new_topics:
    plan.add_session(
        session_date=current_day,
        topic=topic,
        activity_type=ActivityType.STUDY,
        estimated_duration_min=30,
    )
    # Ebbinghaus review schedule
    for offset in ebbinghaus_offsets:
        plan.add_review(topic, current_day + timedelta(days=offset))
```

**Why no LLM here?**

1. **Math is better than LLMs for calendars.** The scheduler is essentially a date-adder: "topic X on day Y, review on day Y+1, Y+3, Y+7..." LLMs are bad at counting dates and occasionally hallucinate.
2. **Tests need determinism.** `pytest` asserts `session_date == date(2026, 6, 2)` — if an LLM chose the date, the test would be flaky.
3. **Speed.** A loop over 30 topics is microseconds. An LLM call is seconds.

**The optional `_polish_with_llm()` step** exists as a hook for the future (e.g., *"Rewrite the plan in a more encouraging tone"*), but the core algorithm is pure Python.

---

### Q: Why is the Progress Tracker a module of functions instead of an Agent class?

**Short answer:** It doesn't need to be a class — it's just math.

```python
# progress.py (module of functions)
def build_report(session: SessionState, today: date | None = None) -> ProgressReport:
    completion_pct = len(session.topics_covered) / total_topics * 100
    weak_areas = session.get_weak_areas()
    streak = _compute_streak(session.activity_dates)
    ...
    return ProgressReport(...)
```

**Analogy:** A class (Agent) is like a robot with its own memory. A module of functions is like a calculator — you feed it numbers, it gives you a result, and it forgets everything immediately.

The Progress Tracker only **reads** `SessionState` and returns numbers. It has no internal state, no LLM calls, no side effects. A class would add unnecessary boilerplate (`__init__`, `self`, inheritance from `BaseAgent`).

---

### Q: Why does `_keyword_classify` check exam commands first?

**Short answer:** Priority order prevents false matches.

```python
def _keyword_classify(self, text: str) -> UserIntent:
    if "register exam" in text:
        return UserIntent.REGISTER_EXAM
    if "remove exam" in text:
        return UserIntent.REMOVE_EXAM
    # ...
    if "schedule" in text:
        return UserIntent.SCHEDULE_SESSION
```

**The danger:** A message like *"register exam: ML, date: 2026-06-01"* also contains the substring `"exam"` and could accidentally match a later check. By putting exam commands at the top, they win before broader patterns like `"schedule"` or `"list"` can steal them.

**Analogy:** It's like a menu with overlapping categories. You check *"is this a specialty burger?"* before *"is this any kind of burger?"* — otherwise every specialty burger gets misclassified.

---

### Q: What happens if the LLM is completely unavailable (no internet, API down)?

**Short answer:** Three layers of fallback guarantee the user never sees a crash.

```
User says "hello"
    │
    ▼
1. classify_intent("hello")
    │   ├── keywords return UNKNOWN
    │   └── _llm_classify tries to call LLM → API down → Exception caught
    │       └── returns UNKNOWN (graceful)
    │
    ▼
2. run() reaches else: UNKNOWN
    │   └── _conversational_fallback tries to call LLM → API down → Exception caught
    │       └── returns _UNKNOWN_FALLBACK_MESSAGE (graceful)
    │
    ▼
3. Frontend renders: "I could not classify that request yet.
                      Try: overview, mindmap, explain concept, progress, or schedule."
```

**Why broad `except Exception`?** We don't care *why* the LLM failed (network, auth, rate limit, timeout) — we care that the user gets a helpful message regardless. The frontend never propagates a raw traceback to the chat window.

---

### Q: Why `stream_string(response.message)` in the frontend instead of `client.chat(...)`?

**Short answer:** The Orchestrator already produced the final text. Don't ask the LLM again.

**Before:**
```python
# route.py — re-streamed through the main LLM
sync_stream = client.chat(session.conversation_history)
await stream_response(sync_to_async_gen(sync_stream))
```
This meant the user saw *whatever the main LLM felt like saying*, not our carefully crafted fallback.

**After:**
```python
# route.py — renders the orchestrator's response directly
await stream_string(response.message)
```
This means the user sees exactly what `_conversational_fallback()` produced — bounded, branded, and helpful.

**Bonus:** `route.py` no longer needs the `client` parameter at all, making the frontend simpler and more focused.

---

### Q: Why `session.framework or "not yet chosen"` in the fallback prompt?

**Short answer:** The prompt must not crash before onboarding.

```python
framework=session.framework or "not yet chosen"
```

If the user opens the chat and types *"hello"* before picking a framework, `session.framework` is `None` or `""`. The LLM prompt would contain `"Framework: None"`, which looks broken. `"not yet chosen"` is a natural phrase the LLM can work with.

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

---

## Framework Choice: Custom Agentic Harness vs. LangChain / LangGraph

StudyMind does **not** use LangChain or LangGraph. It implements the **agentic LLM harness pattern** from the HSLU course directly.

### What we built

- A **central Orchestrator** classifies user intent and routes to specialized agents
- Each agent (`Analyzer`, `Generator`, `Scheduler`, `ProgressTracker`) has a **single purpose** and **typed I/O contracts** via Pydantic
- Communication happens through plain Python function calls, not a framework abstraction

### Why custom over LangChain / LangGraph

| Reason | Explanation |
|---|---|
| **Course requirement** | The HSLU course explicitly teaches the agentic harness pattern. Implementing it manually demonstrates understanding of the underlying concepts. |
| **Full control** | LangChain hides routing logic behind decorators. Our `orchestrator.py` shows the professor exactly how intent classification and fallback work. |
| **Typed contracts** | We use Pydantic v2 models to enforce data shapes at agent boundaries. LangChain's typing is looser and often string-based. |
| **No dependency bloat** | LangChain pulls in 30+ transitive dependencies. Our project has ~10 direct dependencies — easier to explain and debug. |
| **Educational clarity** | A professor can read `orchestrator.classify_intent()` and see the keyword heuristic + LLM fallback in 30 lines. LangChain's equivalent is buried in a `RunnableSequence`. |

### Comparison

| Aspect | Custom (StudyMind) | LangChain | LangGraph |
|---|---|---|---|
| **Framework** | Custom Python | LLM orchestration library | Graph-based agent workflows |
| **Control** | Full | Medium (wrapped in chains) | Medium (wrapped in graph nodes) |
| **Learning value** | High (implements course pattern) | Low (uses pre-built abstractions) | Medium (learns graph concepts) |
| **Best for** | Course projects, strict typing, small agent count | Rapid prototyping, simple RAG | Complex multi-agent workflows |
| **Our justification** | Course pattern + transparency + testability | Hides too much logic | Overkill for 4 linear agents |

### Is this a good choice?

**Yes, for this project.**

- **Transparency**: Every routing decision is visible in `orchestrator.py`. No hidden framework logic.
- **Testability**: Each agent is independently unit-testable because they are plain Python classes with explicit inputs/outputs.
- **Schema safety**: `ConceptCard`, `MCQ`, `MindMapOutput` are Pydantic models — the LLM output is validated before it reaches the UI.
- **Lightweight**: No framework version conflicts or breaking changes from LangChain's rapid release cycle.

**The caveat:** We wrote ~200 lines of orchestration code that LangGraph would provide for free (state management, graph visualization). For a production system with 10+ agents, LangGraph's built-in state persistence and visual debugging would save time. Our MVP has only 4 agents, so the overhead wasn't justified.

### How to justify this in your presentation

**One-liner:**
> "We implemented the agentic LLM harness pattern directly rather than using LangChain or LangGraph. This gives us full control over intent routing, strict Pydantic-typed contracts between agents, and zero framework abstraction overhead — at the cost of writing ~200 lines of custom orchestration code."

**If asked "Why not LangChain?"**
> "LangChain's `AgentExecutor` is a black box for routing logic. Our `OrchestratorAgent` makes every decision — keyword heuristic, LLM fallback, onboarding gate — explicit and testable. For a course project, that transparency is the point."

**If asked "Would you use LangGraph in production?"**
> "Yes, if we scaled beyond 4 agents. LangGraph's state persistence and graph visualization would be worth the dependency. For our MVP scope, plain Python is simpler and clearer."
