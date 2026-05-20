# StudyMind — 5-Week MVP Plan

> Team: Dongyuan, Robin, Semrawit, Andrin (4 people)
> Window: **24 April → 29 May 2026** (M2 presentation at Lecture 07 on 22/05, buffer after)
> Time budget: ~4–6 hrs/person/week alongside other courses ≈ **~100 person-hours total**
> Architecture: kept **as-is** from proposal (Orchestrator + Analyzer + Generator + Scheduler + Progress Tracker + Deployer/Monitor). Implementation details (React vs Streamlit, local vs API LLM) may be adjusted in-flight.

---

## 1. Role Split (4 People)

Each person owns one vertical slice so work can happen in parallel without blocking.

| # | Person    | Ownership                                         | Primary agents              |
| - | --------- | ------------------------------------------------- | --------------------------- |
| A | A  | **Backend & Orchestrator** — FastAPI app, agent loop, session handling, routing | Orchestrator                |
| B | B     | **Knowledge Pipeline** — PDF ingestion, RAG, summarization | Analyzer, Generator         |
| C | C | **Learning Loop & Frontend** — study modes, UI dashboard, spaced-rep logic | Scheduler, Progress Tracker |
| D |   D  | **LLM Infra & DevOps** — `LLMBackend`, local Qwen3 setup OR API, Docker, deploy+monitor | Deployer / Monitor          |

> Assignments are defaults, not walls — swap if strengths differ.

```
┌────────────────────────────────────────────────────────────────┐
│  A owns the "spine" ──► everyone integrates with A's FastAPI  │
│                                                                │
│  B + C produce features ──► D packages + deploys them         │
│                                                                │
│  D provides the LLM client that A/B/C all call                │
└────────────────────────────────────────────────────────────────┘
```

---

## 2. Shared Guardrails (agreed upfront, all weeks)

- **Branching**: `main` is protected. Every change via PR with ≥1 reviewer (lecture 1 page 24).
- **Env**: Only `environment.yaml` — if you `pip install` something, add it there.
- **LLM backend**: swappable via one `LLMBackend` class. Default = Gemini/OpenAI-compatible free tier; local Qwen3 30B is a config switch Andrin owns.
- **Commit cadence**: small commits, push daily, PR by end of each week at the latest.
- **Weekly sync**: 30-min standup (e.g. Monday) to unblock and review.
- **Report** is written **incrementally from Week 2**, not crammed in Week 5.

---

## 3. Week-by-Week Plan

### Week 1 (24 Apr – 30 Apr) — Skeleton & Infra

**Goal**: empty but runnable system. No intelligence yet. Everyone can run `mamba run … && docker compose up` and see a UI + API talking.

| Who | Tasks                                                                                   |
| --- | --------------------------------------------------------------------------------------- |
| A   | `FastAPI` skeleton, `/chat` endpoint stub, chat-session dataclass, JSON serialization  |
| B   | Pick vector store (chroma/faiss), stub `ingest_pdf(path)` returning chunks            |
| C   | Pick frontend stack **this week** (React or Streamlit) + render an empty dashboard    |
| D   | `environment.yaml`, `CICD/Docker/Dockerfile`, `docker-compose.yml`, `LLMBackend` class (calls Gemini) |
| D   | Create `.github/workflows/ci.yml` stub (just `ruff check` on PR) so CI is green from day 1 |
| All | Repo setup on GitHub, agree branching rules, draft README section 1                    |

**Definition of done**:

```
git clone → mamba env create → docker compose up
   └► frontend opens on localhost
   └► POST /chat with {"msg": "hi"} returns an LLM reply
```


---

### Week 2 (1 May – 7 May) — Knowledge Pipeline + Orchestrator v1

**Goal**: upload a PDF, get a summary back. End-to-end path through 3 agents.

| Who | Tasks                                                                                                     |
| --- | --------------------------------------------------------------------------------------------------------- |
| A   | Orchestrator agent loop (system prompt + tool-call loop pattern from `dlm03/notebooks`), `/upload` endpoint |
| B   | **Analyzer**: chunk + embed PDF → vector store. **Generator**: prompt template for exam-focused summary  |
| C   | UI: upload widget + summary display, status spinner                                                      |
| D   | Containerize backend + frontend together, add basic health-check endpoint `/healthz`                     |
| D   | Extend `ci.yml`: add `pytest` + `docker build` checks on every PR                                        |
| All | Report: start Section 1 (Intro) + Section 2 (Architecture) — easy to write now when design is fresh     |

**Definition of done**:

```
User uploads "lecture01.pdf" via UI
   → Orchestrator routes to Analyzer → Generator
   → Summary shown in UI
```

**Risk checkpoint**: Is RAG retrieval returning relevant chunks? If precision is bad, tune chunk size / switch embedding model **now**, not Week 5.

---

### Week 3 (8 May – 14 May) — Study Modes + DevOps Agent v1

**Goal**: learner can *study* with the summary (flashcards + MCQ). First monitoring loop is alive.

| Who | Tasks                                                                                                      |
| --- | ---------------------------------------------------------------------------------------------------------- |
| A   | Route quiz/flashcard requests through Orchestrator; streaming responses to UI                              |
| B   | Quiz generation prompts (flashcards, MCQ, tricky questions) grounded in Generator's summary               |
| C   | **Scheduler** v1 (simple spaced-rep: track `last_seen` + `easiness`), **Progress Tracker** v1 (score log) |
| D   | **Deployer/Monitor agent**: tools for `docker_ps`, `docker_logs`, `restart_service`, `health_probe`       |
| All | Report: start Section 3 (Implementation Details)                                                          |

**Definition of done**:

```
User: "Quiz me on lecture 3"
  → Orchestrator → Scheduler picks weak topic → Generator makes 5 MCQs
  → User answers → Progress Tracker logs score
  → If backend crashes → Deploy/Monitor agent restarts it automatically
```

**Risk checkpoint**: Are agents cleanly separated or is everything collapsing into one big prompt? If so, refactor **this week**.

---

### Week 4 (15 May – 21 May) — Integration, Eval, Polish

**Goal**: system feels like one product, not 6 disconnected pieces. Measurements start.

| Who | Tasks                                                                                           |
| --- | ----------------------------------------------------------------------------------------------- |
| A   | Error handling, graceful fallbacks, chat-session persistence (serialize to disk)                |
| B   | Evaluate summary quality on 2–3 real HSLU lectures (accuracy, coverage) — numbers for report   |
| C   | UI polish: session history, weak-area badges, "study streak" display                            |
| D   | Log-analysis tool for monitor agent: grep errors, count log levels, propose fix                         |
| D   | CD workflow: on merge to `main`, push Docker image to `ghcr.io` (optional but easy points)              |
| All | Report: finish Sections 4 (Results) + 5 (Limitations). Rehearse demo flow.                      |

**Definition of done**: end-to-end demo recorded as a backup in case of live-demo failure on presentation day (page 25 of lecture 1 explicitly allows pre-recorded demos).

**Risk checkpoint**: Is the 15-min presentation story clear? If not, cut a feature — polish > breadth.

---

### Week 5 (22 May – 29 May) — Report, Presentation, Buffer

**Goal**: deliverables locked, no new features.

**Hard freeze**: no new features after **Monday May 19**. Bug fixes + docs only.

| Who | Tasks                                                                              |
| --- | ---------------------------------------------------------------------------------- |
| All | Finish 10-page report (Conclusion + edit pass), build 15-min slide deck           |
| A   | Final README polish, setup script, screenshots                                     |
| B   | Benchmarks table for report (RAG retrieval @k precision, summary quality)          |
| C   | Demo script + backup recording                                                     |
| D   | `docker compose up` must work from clean clone. Tag `v1.0.0` release.             |
| All | **22 May (Fri)**: Milestone 2 presentation + Q&A                                   |
| All | Buffer to 29 May for exam prep                                                     |

---

## 4. CI/CD — Minimum Required Setup

The `CICD/` folder is **mandatory** per Lecture 01 page 24. Keep it small but real.

### Folder layout

```
<repo_root>/
├── .github/
│   └── workflows/
│       ├── ci.yml           ← runs on every PR (lint + test + build)
│       └── cd.yml           ← runs on merge to main (push image) — optional
└── CICD/
    └── Docker/
        ├── Dockerfile            ← backend image
        ├── Dockerfile.frontend   ← frontend image (if separate)
        └── docker-compose.yml    ← wires everything for local run
```

### What each workflow does

```
ci.yml (on PR):                    cd.yml (on merge to main):
┌─────────────────────┐           ┌──────────────────────────────┐
│ 1. checkout code    │           │ 1. checkout code             │
│ 2. setup Python     │           │ 2. docker build              │
│ 3. ruff check       │           │ 3. docker push to ghcr.io    │
│ 4. pytest           │           │ 4. tag release on GitHub     │
│ 5. docker build     │           └──────────────────────────────┘
└─────────────────────┘
   ✗ blocks merge if any step fails
```

### Total effort

| Task                               | Week | Effort  |
| ---------------------------------- | ---- | ------- |
| `Dockerfile` + `docker-compose.yml`| W1   | ~2 hrs  |
| `ci.yml` stub (lint only)          | W1   | ~30 min |
| Extend `ci.yml` (test + build)     | W2   | ~1 hr   |
| `cd.yml` (image push)              | W4   | ~1 hr   |
| **Total (Andrin)**                 |      | **~5 hrs across the project** |

### What NOT to do

- ❌ Auto-deploy to AWS / Azure / any cloud — overkill for a local-first project
- ❌ Kubernetes manifests — out of scope for MVP
- ❌ Multi-stage release pipelines with staging environments

> **Key distinction** to make clear in the report: the `CICD/` folder is *your team's* dev workflow. The **Deployer/Monitor agent** is a *feature* of StudyMind at runtime. They're two different things — both live in the repo, neither replaces the other.

---

## 5. Report-Writing Cadence (so Week 5 isn't hell)

| Week | Report section to draft                                 |
| ---- | ------------------------------------------------------- |
| 1    | Outline only                                            |
| 2    | §1 Introduction + §2 Architecture                       |
| 3    | §3 Implementation Details                               |
| 4    | §4 Results & Evaluations + §5 Limitations               |
| 5    | §6 Conclusion + edit, format, references, figures       |

---

## 6. What To Drop If You Slip

Prioritize in this order. If Week 3 is late, cut from the **bottom** of this list:

```
KEEP (core MVP, will not cut)
├── Orchestrator + Analyzer + Generator
├── Summary generation from PDF
├── 1 study mode (flashcards)
├── Basic FastAPI + frontend
└── Containerized deploy + health checks

NICE-TO-HAVE (cut if slipping)
├── MCQ generation
├── Scheduler spaced-rep
└── Progress Tracker weak-area detection

STRETCH (cut first)
├── Tricky exam-style + exam-format modes
├── Local Qwen3 30B self-host
└── Auto-restart / log-analysis on monitor agent
```

Document whatever you cut in report §5 Limitations + §6 Future Work — graders **reward honest scoping** over over-claiming (page 21: *"we do not expect the model to work in every scenario imaginable, but you should provide a fair analysis"*).

---

## 7. Quick Reference — Grading Alignment

| Grading criterion  | Where your project earns it                                        |
| ------------------ | ------------------------------------------------------------------ |
| Functionality      | Weeks 1–3 (working e2e pipeline)                                   |
| Utility            | Week 4 evaluation on real HSLU lectures                            |
| Usability          | Week 4 UI polish + simple install story in README                  |
| Analysis           | Report §4 + §5 — honest numbers, what fails and why                |

## 8. First 3 Things To Do Today

1. Create the GitHub repo in the HSLU organization, invite all 4 members.
2. Commit `README.md` + empty `environment.yaml` + `.gitignore` + this plan as `docs/PLAN.md`.
3. Schedule the weekly 30-min standup (recurring calendar invite).
