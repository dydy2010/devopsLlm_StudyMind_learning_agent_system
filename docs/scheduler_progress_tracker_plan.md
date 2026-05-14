# Scheduler & Progress Tracker — Implementation Plan

> **Owner:** Dongyuan Gao
> **Tickets:** SM-041 (Scheduler), SM-040 (Progress Tracker)
> **Date:** 11 May 2026 — v2 (revised after review)

---

## 0. Locked Decisions (from review pass)

| # | Decision | Rationale |
|---|----------|-----------|
| 1 | **Exam registry → JSON** at `data/sessions/exams.json` | Type-safe, parseable, future-proof |
| 2 | **Visual artifact for plan & progress** → markdown table in `response.message` for MVP; upgrade to Chainlit element later | Works with both current `main` and Robin's branch without coordination |
| 3 | **CICD → defer to a later phase** | Dockerfile entrypoint depends on Robin's `app.py` final location (currently moving from `src/studymind/frontend/app.py` → repo root `app.py`). Doing CICD now would force a rewrite once that merges. |
| 4 | **Topic source → from RAG** via `VectorStore.get_all_documents()` metadata `section` field | No dependency on AnalyzerAgent being merged; pulls real topics from the indexed PyTorch docs |
| 5 | **Spaced repetition → Ebbinghaus Forgetting Curve** with day-level intervals: 1, 3, 7, 30 days | Scientifically grounded, matches user's reference; minute-level intervals (20min/1hr) belong in active-recall WITHIN a session, not multi-day scheduling |
| 6 | **LLM-agnostic design** — scheduler & progress tracker work fully **without any LLM call**; LLM enhancement is opt-in via injection | Works offline, on free tiers, on local Ollama, and on slow networks — no surprises during the demo |

---

## 1. What Already Exists

```
Already done                          Still being built (by others)
──────────────────────────────────    ──────────────────────────────
SessionState (core/session_state.py)  AnalyzerAgent    → Andrin
  ├── topics_covered                  GeneratorAgent   → Semrawit
  ├── performance (per-topic scores)  Frontend rework  → Robin
  ├── get_weak_areas()                  (BDL-24/frontend-scaffold)
  ├── record_mcq_result()
  └── is_ready_for_intent()

OrchestratorAgent (agents/orchestrator.py)
  ├── SCHEDULE_SESSION intent  → calls scheduler.run(session)
  └── CHECK_PROGRESS intent    → calls session.get_weak_areas()

SchedulerAgent (agents/scheduler.py)
  └── stub: raise NotImplementedError

Schemas (core/schemas.py)
  ├── ScheduledSession(date, topic, activity_type, duration_min)
  ├── LearningPlan(sessions, weak_areas_prioritised)
  └── ActivityType(study, practice_mcq, review, recap)

Prompts (prompts/scheduler.py)
  └── SCHEDULER_USER_TEMPLATE already exists

RAG layer (rag/vector_store.py + rag/retriever.py)
  └── fully working — exposes get_all_documents() with section metadata

LLMClient (core/llm_client.py)
  └── fully working (Anthropic, OpenAI, Ollama, Gemini)
```

---

## 2. Architecture Overview

```
User (Chainlit chat)
    │
    ▼
┌──────────────────────────┐
│   Chainlit Frontend       │
│  (renders markdown tables │
│   from response.message)  │
└──────┬───────────────────┘
       │
       ▼
┌──────────────────────────┐
│   OrchestratorAgent       │  ← classifies intent
└──────┬───────────────────┘
       │
       ├── "schedule my learning" ──► SchedulerAgent.run(session)
       │                                  │
       │                                  ├── reads session.deadline           (overall)
       │                                  ├── reads session.exam_registry      (exam checkpoints)
       │                                  ├── reads session.topics_covered
       │                                  ├── reads session.performance        (with last_attempted)
       │                                  ├── reads session.get_weak_areas()
       │                                  ├── reads topic_catalog.from_rag()   (NEW)
       │                                  └── returns LearningPlan
       │
       ├── "check my progress" ──────► ProgressTracker.build_report(session)
       │                                  │
       │                                  ├── completion %
       │                                  ├── weak / strong areas
       │                                  ├── study streak (consecutive days)
       │                                  └── returns ProgressReport
       │
       └── "register exam ..." ──────► ExamRegistry helpers
                                          │
                                          ├── add_exam() / list_exams() / remove_exam()
                                          └── persisted to data/sessions/exams.json
```

---

## 3. New Components to Build

### 3.1 Exam Registry — Persistent JSON

**User interaction in chat:**
```
User: "register exam: Deep Learning, date: 2026-06-15, topics: CNN, RNN, transformers"
Bot:  "✓ Registered exam 'Deep Learning' on 2026-06-15 (3 topics)."

User: "show my exams"
Bot:  [markdown table of all exams]

User: "remove exam: Deep Learning"
Bot:  "✓ Removed exam 'Deep Learning'."
```

**Schema (added to `core/schemas.py`):**
```python
class ExamEntry(BaseModel):
    subject: str                  # "Deep Learning"
    exam_date: date               # 2026-06-15
    topics: list[str]             # ["CNN", "RNN", "transformers"]

    @property
    def days_until(self) -> int:
        return (self.exam_date - date.today()).days

    @property
    def priority(self) -> str:    # auto-computed
        d = self.days_until
        if d < 7:  return "high"
        if d < 14: return "medium"
        return "low"
```

**Added to `SessionState`:**
```python
exam_registry: list[ExamEntry] = field(default_factory=list)
```

**Coexistence with `session.deadline`:**
- `session.deadline` = **overall framework mastery deadline** (when does the user want to finish learning PyTorch?)
- `exam_registry` = **specific exam checkpoints within that deadline**
- Scheduler uses the **earliest of (deadline, all exam_dates)** as the planning horizon

**Persistence:** `data/sessions/exams.json` (one file per session for MVP, simple JSON list).

---

### 3.2 Scheduler Agent — Learning Plan Generator

**Spaced repetition based on Ebbinghaus Forgetting Curve:**

```
After first study of a topic, schedule reviews at:
  +1 day   (catches the steepest 33% retention drop)
  +3 days  (consolidation)
  +7 days  (long-term memory)
  +30 days (mastery — only if before deadline)
```

The minute-level intervals (20min, 1hr, 12hr) from the reference belong to
**active recall WITHIN a study session** — they will be handled by the Generator's
MCQ flow later, not by this multi-day scheduler.

**Topic source — from RAG:**

```python
# New helper: core/topic_catalog.py
def get_framework_topics(framework: str = "pytorch") -> list[str]:
    """Pull unique topic names from indexed RAG docs via 'section' metadata."""
    store = VectorStore(settings.vector_store_path)
    docs = store.get_all_documents()
    sections = {d.metadata.get("section", "") for d in docs}
    return sorted(s for s in sections if s)  # de-dup + drop empties

# Fallback if RAG is empty (e.g. fresh clone, no ingest yet):
DEFAULT_PYTORCH_TOPICS = [
    "Tensors", "Autograd", "nn.Module", "Optimizers",
    "DataLoader", "Loss Functions", "CUDA", "Saving & Loading",
]
```

**Activity types — gated by feature availability:**

```python
@dataclass
class SchedulerConfig:
    enable_mcq_sessions: bool = False   # flip to True when Generator ships
    enable_llm_enhanced: bool = False   # flip to True for optional LLM polish
```

When `enable_mcq_sessions=False`, scheduler emits only `STUDY`, `REVIEW`, `RECAP`.

**Duration heuristics (in minutes):**
| Activity | New topic | Review | Recap |
|----------|-----------|--------|-------|
| Duration | 30 | 20 | 45 |

**Scheduling algorithm (deterministic, step by step):**

```
1. Compute planning horizon
   horizon = min(session.deadline, earliest_exam_date)
   days_available = (horizon - today).days

2. Classify every topic
   all_topics = get_framework_topics() | exam_topics_from_registry
   for topic in all_topics:
     status = "weak"     if topic in get_weak_areas()
              "new"      if topic not in topics_covered
              "covered"  otherwise

3. Build the daily queue
   day 1..N:
     - 1 NEW topic (study, 30min)
     - schedule review +1, +3, +7, +30 days (review, 20min)
     - weak topics get re-injected as REVIEW with double frequency
   final day: RECAP of all weak areas (45min)

4. Exam-day awareness
   for each exam in exam_registry:
     -1 day before exam: insert RECAP of exam.topics

5. Return LearningPlan(sessions=[...], weak_areas_prioritised=[...])
```

**Two execution modes (LLM-aware):**

```python
class SchedulerAgent:
    def __init__(self, llm_client: StudyMindLLMClient | None = None):
        self.llm = llm_client  # None → deterministic only

    def run(self, session: SessionState) -> LearningPlan:
        plan = self._build_plan_deterministic(session)  # always runs
        if self.llm is not None:
            try:
                plan = self._polish_with_llm(plan, session)
            except Exception as exc:
                logger.warning("LLM polish failed (%s) — using deterministic plan", exc)
        return plan
```

- **Default (deterministic)** — no LLM call at all. Runs offline, on free tiers, on broken Ollama. Fully unit-testable. **Always produces a valid plan.**
- **LLM-enhanced (optional)** — when an `llm_client` is injected, the deterministic plan is passed to the LLM for natural-language polish (reorder topics, add reasoning) using the existing `SCHEDULER_USER_TEMPLATE`. Provider-agnostic: works with Anthropic, OpenAI, Gemini, Ollama-cloud, Ollama-local — whichever the user selected in the Chainlit settings panel.
- **Graceful fallback** — if the LLM call fails (Ollama not running, API key missing, network down, rate-limited), the deterministic plan is returned silently with a log warning. The user **always** gets a plan.

Ship the deterministic mode first. Wire the LLM client injection in Step 5 only after deterministic tests pass.

---

### 3.3 Progress Tracker — Analysis Layer

**Required data model change** (small, additive):

```python
# In core/schemas.py — extend TopicPerformance
class TopicPerformance(BaseModel):
    attempts: int = 0
    correct: int = 0
    last_attempted: date | None = None   # NEW — enables streak + spaced rep
```

`record_mcq_result()` and `update_topics_covered()` must set `last_attempted = date.today()`.

**Schema:**
```python
class ProgressReport(BaseModel):
    total_topics: int
    topics_covered: int
    completion_percentage: float
    weak_areas: list[str]
    strong_areas: list[str]
    study_streak: int          # consecutive days with any activity
    days_until_deadline: int
    next_exam: ExamEntry | None
    recommendation: str        # template-based by default; optionally LLM-polished
```

**Where it lives:** `src/studymind/core/progress.py` — pure functions, no LLM dependency by default.

**Recommendation generation:**
- **Default (no LLM):** template strings like `f"Focus on {weakest_topic} — your weakest area with {score}% retention."` Always works, always fast.
- **Optional LLM polish:** a `build_report(session, llm_client=None)` signature lets the orchestrator pass in the user's selected client for a more nuanced coaching message. Falls back to template on any failure.

**Streak computation:**
```
Sort all last_attempted dates.
Walk backward from today: each consecutive day with ≥1 activity = +1 streak.
Break on first gap.
```

---

### 3.4 Visual Artifact — How Plan & Progress Render

The frontend (both current main and Robin's branch) renders `response.message` as
markdown. We exploit this: format structured data as **markdown tables** inside
the message. No frontend coordination required.

**Learning plan rendering:**
```markdown
📅 **Your Study Plan — 14 days to deadline**

| Date       | Topic           | Activity      | Duration |
|------------|-----------------|---------------|----------|
| 2026-05-12 | Tensors         | 📖 Study      | 30 min   |
| 2026-05-13 | Tensors         | 🔁 Review     | 20 min   |
| 2026-05-13 | Autograd        | 📖 Study      | 30 min   |
| ...        | ...             | ...           | ...      |
| 2026-05-25 | All weak areas  | 🎯 Recap      | 45 min   |

**Prioritised weak areas:** Autograd, Optimizers
```

**Progress report rendering:**
```markdown
📊 **Your Progress**

```
Completion:  ████████░░░░░░░░░░  42% (8 / 19 topics)
Streak:      🔥 3 days
Deadline:    14 days remaining
Next exam:   Deep Learning in 5 days
```

| Strong areas ✅ | Weak areas ⚠️ |
|----------------|---------------|
| Tensors        | Autograd      |
| nn.Module      | Optimizers    |

💡 *Recommendation: Focus on Autograd today — your weakest topic and required for next week's exam.*
```

**Upgrade path:** Once Robin's frontend is merged, we can replace these tables
with proper Chainlit `cl.Element` artifacts (cards, charts). The data layer
doesn't change.

**Frontend caveat (Robin's `BDL-24/frontend-scaffold`):** the new `app.py` re-streams
the orchestrator's response through the LLM via `client.chat(messages=conversation_history)`.
This risks the LLM rewording or breaking our carefully-formatted markdown table.
**Mitigation:** in our orchestrator update (Step 5), we set `response.message` to a
**self-contained, final-form** markdown block. If Robin's flow stays as-is, we will
coordinate with him to add a `final: bool` flag on `OrchestratorResponse` so the
frontend can skip LLM re-streaming for structured outputs (plans, progress reports).
The current `main` frontend already renders the message directly — no issue there.

---

### 3.5 LLM Service Strategy

The app supports five LLM providers via `StudyMindLLMClient`: **Anthropic**, **OpenAI**,
**Gemini**, **Ollama Cloud**, **Ollama Local**. The user picks one at runtime in the
Chainlit settings panel (Robin's `chat_settings.py`).

**Design rules for our work:**

| Rule | Why |
|------|-----|
| **Never instantiate an LLM client directly.** Receive it via injection. | Respects the user's provider choice; no double-config; consistent with how Robin wires the client in `on_chat_start`. |
| **Every LLM call is in a try/except with a deterministic fallback.** | Local Ollama may be offline; API keys may be missing; rate limits exist. The user must never see a crash. |
| **No LLM call is required for the core flow.** | Scheduler builds a valid plan deterministically. Progress report uses templates. LLM is icing, not foundation. |
| **All LLM calls log latency.** | Local Ollama (Qwen3 30B) can take 10–30s; online APIs take 1–3s. Logging lets us measure for the report. |
| **Prefer one LLM call per user message.** | Don't fan out: e.g., don't call the LLM once for the plan and again for the recommendation. Latency adds up, especially on local Ollama. |

**Provider-specific notes:**

```
Anthropic / OpenAI / Gemini:
  • Fast (1–3s), reliable, costs per token
  • Need API keys → already loaded in core/config.py
  • Default choice for demos

Ollama Cloud:
  • API-key based, similar latency to OpenAI
  • Free tier available

Ollama Local (e.g. Qwen3 30B from proposal):
  • No API key, no cost, fully private
  • Slow first response (model load), 10–30s/response on consumer hardware
  • Server may not be running → connection refused
  • Our fallback path is critical here
```

**Token budget for our LLM calls (when enabled):**

| Call | Approx tokens | Notes |
|------|--------------|-------|
| Scheduler LLM polish | 1–2k in, 0.5–1k out | Plan + weak areas + exams as context |
| Progress recommendation polish | 0.5–1k in, 0.2k out | Report stats + weakest topic |

Well within any provider's window — no truncation logic needed.

---

## 4. Integration with Unfinished Components

```
What the scheduler needs          Where it comes from
────────────────────────────────  ──────────────────────────────────────
Framework topic list              RAG vector store metadata (already exists)
                                  + DEFAULT_PYTORCH_TOPICS fallback
Topics already studied            session.topics_covered (exists)
Weak areas                        session.get_weak_areas() (exists)
last_attempted dates              session.performance[topic].last_attempted (NEW field)
Deadline + exams                  session.deadline + session.exam_registry (NEW)
```

**Zero blocking dependencies.** Andrin's RAG is already merged into `main`,
Semrawit's MCQs are gated behind a config flag, Robin's frontend just consumes
markdown tables.

---

## 5. Files to Create / Modify

| File | Action | Why |
|------|--------|-----|
| `src/studymind/core/schemas.py` | MODIFY | Add `ExamEntry`, `ProgressReport`; extend `TopicPerformance` with `last_attempted` |
| `src/studymind/core/session_state.py` | MODIFY | Add `exam_registry`, exam CRUD methods, JSON persistence, update `record_mcq_result` to set `last_attempted` |
| `src/studymind/core/progress.py` | CREATE | Pure functions building `ProgressReport` + markdown formatter |
| `src/studymind/core/topic_catalog.py` | CREATE | `get_framework_topics()` from RAG + fallback list |
| `src/studymind/agents/scheduler.py` | MODIFY | Implement `run()` with Ebbinghaus algorithm + `SchedulerConfig` + markdown formatter; accept optional `llm_client` in constructor with try/except fallback |
| `src/studymind/agents/orchestrator.py` | MODIFY | Add `REGISTER_EXAM`, `LIST_EXAMS`, `REMOVE_EXAM` intents; upgrade `CHECK_PROGRESS` and `SCHEDULE_SESSION` to embed markdown tables in `response.message`; pass `llm_client` through to scheduler & progress builder when present |
| `src/studymind/frontend/app.py` (or root `app.py` once Robin merges) | MODIFY | Pass `client` from `cl.user_session` into `OrchestratorAgent(...)` so the scheduler receives the user's chosen LLM provider |
| `tests/unit/test_scheduler.py` | MODIFY | Replace stub with real tests (7-day, 14-day, with/without exams) |
| `tests/unit/test_progress.py` | CREATE | Tests for `ProgressReport`, streak edge cases |
| `tests/unit/test_session_state.py` | MODIFY | Add exam registry + persistence tests |
| `tests/unit/test_orchestrator.py` | MODIFY | Add tests for new exam intents |

---

## 6. Implementation Order

```
Step 1 — Schemas + SessionState changes (foundation)
        ├── Add ExamEntry, ProgressReport schemas
        ├── Add last_attempted to TopicPerformance
        ├── Add exam_registry + CRUD + JSON persistence to SessionState
        └── Unit tests
                                                            ~1.5h

Step 2 — Topic catalog
        ├── core/topic_catalog.py
        └── Unit test (mock RAG store)
                                                            ~0.5h

Step 3 — Scheduler implementation
        ├── 3a: deterministic mode (Ebbinghaus, SchedulerConfig, formatter)
        ├── 3b: optional LLM-enhanced mode (with try/except fallback)
        ├── Unit tests for both (mock the LLM client)
        └── 7-day, 14-day, exam-aware scenarios
                                                            ~2h

Step 4 — Progress Tracker
        ├── core/progress.py — report builder
        ├── Streak computation
        ├── Markdown formatter
        └── Unit tests
                                                            ~1h

Step 5 — Orchestrator wiring
        ├── REGISTER_EXAM / LIST_EXAMS / REMOVE_EXAM intents
        ├── Upgrade SCHEDULE_SESSION + CHECK_PROGRESS to embed markdown
        └── Update orchestrator tests
                                                            ~1h

Step 6 — Manual end-to-end test in Chainlit
        └── Verify markdown rendering, exam flow, plan generation
                                                            ~0.5h

Total: ~6.5 hours
```

---

## 7. CICD — Deferred (and why)

CICD is **deferred to after the scheduler + progress tracker ship**. Reasons:

1. **Dockerfile entrypoint is unstable.** Robin's branch moves `app.py` from
   `src/studymind/frontend/app.py` to the repo root. Locking the Dockerfile
   `CMD` now means rewriting it after Robin merges.

2. **CI test matrix needs working tests first.** The scheduler tests don't exist
   yet — wiring CI now would only run lint + the orchestrator tests, which we
   already get locally.

3. **Total CICD effort is ~2-3 hours** and can land in a single afternoon once
   the frontend entrypoint is fixed. Doing it after Robin's merge is strictly
   more efficient.

**Trigger to start CICD:** Robin's `BDL-24/frontend-scaffold` merges to `main`,
OR the Week 4 polish phase starts — whichever comes first.

---

## 8. What Can Be Done Right Now (No Waiting)

Steps 1-5 are entirely independent of teammates. The RAG dependency (Step 2) is
already merged on main. Step 6 (manual Chainlit test) works against today's
`src/studymind/frontend/app.py` — no need to wait for Robin's branch.
