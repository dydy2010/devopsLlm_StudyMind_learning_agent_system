# StudyMind — 4-Week MVP Plan (DevOps + LLM)

> **Team**: Dongyuan, Robin, Semrawit, Andrin (4 people)
> **Window**: 4 weeks to Milestone 2 presentation
> **Time budget**: ~4–6 hrs/person/week alongside other courses ≈ **~80 person-hours total**
> **Primary demo scenario**: Learn PyTorch fundamentals by a fixed deadline using uploaded official documentation.

---

## 1) Project Positioning

StudyMind is an AI-powered study companion focused on **technical upskilling under a deadline**.

> A multi-agent learning assistant that helps engineers learn a new framework (for example PyTorch, Kubernetes, Terraform) before a target date, with adaptive practice and weak-area feedback.

This aligns naturally with DevOps because fast, structured upskilling is a real engineering/team need.

---

## 2) Motivation

Engineers and postgraduate students often need to learn unfamiliar technical frameworks quickly while balancing work and other responsibilities.

Typical methods (re-reading notes, passive review) are low-retention. Better methods (active recall, spaced practice, self-explanation) require planning and consistency, which are hard to maintain manually.

LLM agents can help by:
- turning large documentation into focused learning paths,
- generating targeted exercises,
- adapting study plans based on performance,
- prioritizing weak areas before deadlines.

---

## 3) Problem Statement

StudyMind addresses three practical problems:

1. **Passive learning behavior**: learners default to low-effectiveness methods.
2. **Fragmented technical material**: docs, tutorials, notes, and examples are disconnected.
3. **No adaptive planning**: most tools do not dynamically reprioritize weak topics with a fixed exam/interview/project deadline.

---

## 4) Proposed Solution (MVP)

A multi-agent system where users upload technical resources (for example framework docs), set a target date, and receive adaptive study support.

### Core MVP scope (4-week target)
- End-to-end flow for one scenario: learn one framework by a deadline.
- One strong study mode first (flashcards **or** MCQ).
- Basic adaptive loop based on weak-topic signals.

### Core user flow
1. User selects framework + deadline + target level.
2. StudyMind ingests docs using RAG.
3. StudyMind generates a focused learning roadmap and exercises.
4. User completes sessions in one selected MVP mode (flashcards or MCQ).
5. StudyMind tracks weak areas and adjusts next sessions.

---

## 5) Architecture

### Agents
- **Orchestrator**: receives requests, routes tasks, combines outputs.
- **Analyzer**: ingests and indexes docs with RAG, extracts core topics.
- **Generator**: creates concise summaries and practice tasks.
- **Scheduler (lightweight module v1)**: rule-based timeline from deadline + performance.
- **Progress Tracker (lightweight module v1)**: tracks results and flags weak areas.

### Interface and backend
- **FastAPI** backend for orchestration endpoints.
- **React** dashboard/chat UI.
- Local or hosted LLM backend via OpenAI-compatible API.

### System architecture (diagram)

```mermaid
flowchart TD
    A[Student UI\nReact Dashboard + Chat] --> B[FastAPI API Layer]
    B --> C[Orchestrator]

    C --> D[Analyzer\nRAG ingestion + retrieval]
    C --> E[Generator\nsummary + one study mode]
    C -.->|nice-to-have| F[Scheduler v1\nrule-based planning]
    C -.->|nice-to-have| G[Progress Tracker v1\nweak-topic detection]

    D -->|retrieved chunks| E
    D <--> H[(Vector DB)]
    D <--> I[(Document Store)]
    F -.-> J[(Study Plan Store)]
    G -.-> K[(Progress Store)]

    C --> L[LLM Backend Adapter\nOpenAI-compatible]
    D --> L
    E --> L
    L --> M[Model Provider\nLocal llama.cpp or hosted API]

    G -.->|weak-area feedback| C
    F -.->|next-session plan| C
    C --> A
```

> Solid lines = core MVP. Dashed lines = nice-to-have (see Priority Drop List, Section 13).

### Runtime flow (step-by-step)

```mermaid
flowchart LR
    subgraph Phase 1: Initial setup
        U[User uploads docs + sets deadline] --> R[Analyzer indexes docs via RAG]
        R --> G1[Generator creates summary + first tasks]
    end

    subgraph Phase 2: Study loop
        G1 --> S[User completes study session]
        S --> S2[User requests more tasks]
        S2 --> G2[Generator creates next tasks]
        G2 --> S
        S -.-> P[Progress Tracker updates scores]
        P -.-> Q[Scheduler adjusts next session]
        Q -.-> G2
    end
```

> Phase 1 runs once per document upload. Phase 2 repeats each study session. The solid loop (S → S2 → G2 → S) is the core MVP — the user can keep studying even without adaptation. The dashed path (S → P → Q → G2) adds adaptive reprioritization if Scheduler and Progress Tracker are implemented.

---

## 6) Why this fits DevOps + LLM

The key DevOps connection is **engineering upskilling as an operational capability**:
- teams frequently need to ramp up on new frameworks/tools quickly,
- StudyMind provides structured, measurable, deadline-driven learning support,
- this can reduce onboarding and transition time in real engineering workflows.

So the project is not "deployment automation" DevOps, but **human-capability automation for engineering workflows**, enabled by LLM agents.

> **Key distinction for the report**: the `CICD/` folder is the team's own dev workflow. The StudyMind agents are a feature of the product at runtime. They are two different things — both live in the repo, neither replaces the other.

---

## 7) Role Split (4 people)

Each person owns one vertical slice so work can happen in parallel without blocking.

| # | Person    | Ownership                                                                          | Primary agents              |
|---|-----------|------------------------------------------------------------------------------------|-----------------------------|
| A | Person A  | **Backend & Orchestrator** — FastAPI app, agent loop, session handling, routing     | Orchestrator                |
| B | Person B  | **Knowledge Pipeline** — PDF ingestion, RAG, summarization                         | Analyzer, Generator         |
| C | Person C  | **Learning Loop & Frontend** — study modes, UI dashboard, spaced-rep logic         | Scheduler, Progress Tracker |
| D | Person D  | **LLM Infra & DevOps** — `LLMBackend`, local/API setup, Docker, CI/CD             | Infra + CI/CD               |

```
A owns the "spine" → everyone integrates with A's FastAPI
B + C produce features → D packages + deploys them
D provides the LLM client that A/B/C all call
```

> Assignments are defaults, not walls — swap if strengths differ.

---

## 8) Shared Guardrails (agreed upfront, all weeks)

- **Branching**: `main` is protected. Every change via PR with >= 1 reviewer.
- **Env**: Only `environment.yaml` — if you `pip install` something, add it there.
- **LLM backend**: swappable via one `LLMBackend` class. Default = Gemini/OpenAI free tier; local model is a config switch.
- **Commit cadence**: small commits, push daily, PR by end of each week at the latest.
- **Weekly sync**: 30-min standup to unblock and review.
- **Report**: written incrementally from Week 2, not crammed in Week 4.

---

## 9) Implementation Plan (4 weeks, 4 people)

### Week 1: Skeleton & Infra

**Goal**: empty but runnable system. No intelligence yet. Everyone can run `mamba env create` and see a UI + API talking.

| Who | Tasks |
|-----|-------|
| A   | FastAPI skeleton, `/chat` endpoint stub, chat-session dataclass, JSON serialization |
| B   | Pick vector store (chroma/faiss), stub `ingest_pdf(path)` returning chunks |
| C   | Pick frontend stack (React or Streamlit), render an empty dashboard |
| D   | `environment.yaml`, `Dockerfile`, `docker-compose.yml`, `LLMBackend` class (calls Gemini free tier) |
| D   | Create `.github/workflows/ci.yml` stub (just `ruff check` on PR) so CI is green from day 1 |
| All | Repo setup on GitHub, agree branching rules, draft README section 1 |

**Definition of done**:
```
git clone → mamba env create → docker compose up
  → frontend opens on localhost
  → POST /chat with {"msg": "hi"} returns an LLM reply
```

---

### Week 2: Knowledge Pipeline + Orchestrator v1

**Goal**: upload a PDF, get a summary back. End-to-end path through 3 agents.

| Who | Tasks |
|-----|-------|
| A   | Orchestrator agent loop (system prompt + tool-call loop), `/upload` endpoint |
| B   | **Analyzer**: chunk + embed PDF → vector store. **Generator**: prompt for exam-focused summary |
| C   | UI: upload widget + summary display, status spinner |
| D   | Containerize backend + frontend together, add `/healthz` endpoint |
| D   | Extend `ci.yml`: add `pytest` + `docker build` checks on every PR |
| D   | Help B with PDF parsing / embedding setup if RAG pipeline is behind |
| All | Report: start Section 1 (Intro) + Section 2 (Architecture) |

**Definition of done**:
```
User uploads "pytorch_tutorial.pdf" via UI
  → Orchestrator routes to Analyzer → Generator
  → Summary shown in UI
```

**Risk checkpoint**: Is RAG retrieval returning relevant chunks? If precision is bad, tune chunk size / switch embedding model **now**, not Week 4.

---

### Week 3: Study Modes + Adaptation + UI

**Goal**: learner can study with the material (one mode). Scheduler and Progress Tracker are alive.

| Who | Tasks |
|-----|-------|
| A   | Route quiz/flashcard requests through Orchestrator; streaming responses to UI |
| B   | Study mode generation prompts (flashcards or MCQ) grounded in Generator's summary |
| C   | **Scheduler** v1 (simple rule-based: track `last_seen` + `easiness`), **Progress Tracker** v1 (score log) |
| C   | Minimal usable dashboard/chat interface |
| D   | Help C with frontend dashboard; set up `promptfoo` config skeleton |
| All | Report: start Section 3 (Implementation Details) |

**Definition of done (core)**:
```
User: "Quiz me on tensors"
  → Orchestrator → Generator makes flashcards or MCQs from RAG content
  → User answers → can request more tasks
```

**Definition of done (with nice-to-haves)**:
```
Same as above, plus:
  → Progress Tracker logs score
  → Scheduler picks weak topic for next session
  → Next session reflects weak-area reprioritization
```

**Risk checkpoint**: Are agents cleanly separated or is everything collapsing into one big prompt? If so, refactor **this week**.

---

### Week 4: Evaluation + Report + Presentation

**Goal**: system feels like one product. Measurements done. All deliverables ready.

| Who | Tasks |
|-----|-------|
| A   | Error handling, graceful fallbacks, chat-session persistence |
| B   | Evaluate summary quality on real docs (accuracy, coverage) — numbers for report |
| C   | UI polish: session history, weak-area indicators |
| D   | Verify `docker compose up` works from clean clone. Tag `v1.0.0` release |
| D   | Run `promptfoo` evaluation checks; help write report CI/CD + infra sections |
| All | Finish report, build slide deck, record backup demo |

**Hard freeze**: no new features after mid-Week 4. Bug fixes + docs only.

### Milestone 2 deliverables (Week 4 time split)
- **10-page report** (~30% of Week 4 effort)
  - Structure: introduction, architecture, implementation, results/evaluation, limitations, conclusion.
- **Presentation (15 min) + Q&A (5 min)** (~20% of Week 4 effort)
  - Include one stable live demo scenario and one fallback recording.
- **Stabilization and bug fixing** (~50% of Week 4 effort)

**Risk checkpoint**: Is the 15-min presentation story clear? If not, cut a feature — polish > breadth.

---

## 10) CI/CD Setup (required by course)

The `CICD/` folder is mandatory per course requirements. Keep it small but real.

### Folder layout
```
<repo_root>/
├── .github/
│   └── workflows/
│       ├── ci.yml           ← runs on every PR (lint + test + build)
│       └── cd.yml           ← runs on merge to main (push image) — optional
└── CICD/
    └── Docker/
        ├── Dockerfile
        ├── Dockerfile.frontend   ← if separate
        └── docker-compose.yml
```

### CI effort estimate

| Task                               | Week | Effort  |
|------------------------------------|------|---------|
| `Dockerfile` + `docker-compose.yml`| W1   | ~2 hrs  |
| `ci.yml` stub (lint only)          | W1   | ~30 min |
| Extend `ci.yml` (test + build)     | W2   | ~1 hr   |
| `cd.yml` (image push) — optional   | W4   | ~1 hr   |

### What NOT to do
- No auto-deploy to AWS/Azure/cloud — overkill for local-first project.
- No Kubernetes manifests — out of scope.
- No multi-stage release pipelines.

---

## 11) Report-Writing Cadence

Write incrementally so Week 4 is not a crunch.

| Week | Report section to draft                               |
|------|-------------------------------------------------------|
| 1    | Outline only                                          |
| 2    | §1 Introduction + §2 Architecture                     |
| 3    | §3 Implementation Details                             |
| 4    | §4 Results & Evaluations + §5 Limitations + §6 Conclusion + final edit |

---

## 12) Evaluation Plan

Evaluate across the course dimensions using concrete MVP metrics:

### Functionality (does it work end-to-end?)
- **E2E success rate**: successful runs / 10 scripted test runs of the PyTorch scenario (target: >= 8/10).
- **API stability**: non-error responses / total API calls during the 10 scripted runs (target: >= 95%).
- **Reproducibility**: clone repo → `mamba env create` → `docker compose up` succeeds on 2 team machines (target: pass).

### Utility (is it helpful for learning?)
- **Exercise usefulness score**: average 1–5 rating after each session (target: >= 3.5/5).
- **Content correctness**: correct study items / 20 sampled items checked against cited source chunks (target: >= 80%).

### Usability (is it easy to use?)
- **Time-to-first-plan**: time from upload to first generated study plan (target: <= 3 minutes median).
- **Workflow clarity score**: average 1–5 rating on "easy to understand next step" (target: >= 3.5/5).

### Analysis (quality + behavior)
- **Retrieval concept hit@3**: expected concept appears in top-3 retrieved chunks for 20 queries (target: >= 70%).
- **Adaptation accuracy**: when weak topic is injected, next plan prioritizes it in top-2 topics (target: >= 8/10 cases).
- **Response latency**: p95 response time for generation calls (target: <= 10 seconds on chosen setup).

### Prompt evaluation support
- Use `promptfoo` with a small fixed test set (8–12 cases) for repeatable prompt checks.
- Focus checks on: format compliance, source grounding/citation presence, and weak-topic adaptation behavior.
- Keep this lightweight for MVP (module-level checks, not full end-to-end automation).

### Tools
- `promptfoo`: module-level prompt regression checks.
- `pytest` + FastAPI `TestClient`: endpoint/functionality checks.
- Simple CSV/JSON logs + one notebook/script: compute metrics and summary tables.

---

## 13) Priority Drop List

If you slip behind schedule, cut from the **bottom** of this list first:

```
KEEP (core MVP — will not cut)
├── Orchestrator + Analyzer + Generator
├── Summary generation from PDF
├── 1 study mode (flashcards or MCQ)
├── Basic FastAPI + frontend
└── Containerized deploy + CI green

NICE-TO-HAVE (cut if slipping)
├── Second study mode (MCQ if flashcards is primary, or vice versa)
├── Scheduler spaced-rep logic
└── Progress Tracker weak-area detection

STRETCH (cut first)
├── Tricky exam-style questions
├── Local 30B model self-host
├── Advanced trend analytics
└── Deployer/Monitor automation agent
```

Document whatever you cut in report §5 Limitations + §6 Future Work — graders **reward honest scoping** over over-claiming.

---

## 14) Risks and Mitigation

- **Hallucination / incorrect explanations**
  - Mitigation: source-grounded answers with citations, confidence flags.
- **Scope risk (too many features, too little time)**
  - Mitigation: follow the priority drop list strictly. Ship one strong mode first.
- **Compute constraints for local models**
  - Mitigation: model quantization and provider fallback through `LLMBackend` abstraction.
- **RAG retrieval quality is poor**
  - Mitigation: test retrieval in Week 2, tune chunk size / embedding model early.
- **Team coordination gaps**
  - Mitigation: weekly standups, daily pushes, protected main branch with PR reviews.

---

## 15) Grading Alignment

| Grading criterion  | Where the project earns it                                    |
|--------------------|---------------------------------------------------------------|
| Functionality      | Weeks 1–3: working e2e pipeline                               |
| Utility            | Week 4: evaluation on real PyTorch docs                        |
| Usability          | Week 4: UI polish + simple install story in README             |
| Analysis           | Report §4 + §5: honest numbers, what fails and why            |

---

## 16) Conclusion

StudyMind is a feasible MVP for 4 people in 4 weeks if the team prioritizes:
1. a strong end-to-end flow over many half-built features,
2. one reliable study mode with adaptive feedback,
3. measurable evaluation with concrete targets,
4. a clear DevOps-relevant demo scenario (learning PyTorch under a deadline).

---

## Appendix A — Framework-Learning Skill Prompt

### Why use a shared prompt contract
- Keeps outputs aligned with deadline and target level.
- Reduces random response styles.
- Makes evaluation easier because behavior is predictable.

### Minimal prompt contract (template)

```text
You are StudyMind, an engineering learning coach.
Goal: help the user become proficient in {framework} by {deadline}.
Current level: {beginner/intermediate}.
Available study time: {x hours/day}.

Always:
1) Prioritize high-impact topics for real-world use.
2) Use active recall and short practice tasks.
3) Adapt next tasks based on weak areas.
4) Keep explanations concise and practical.
5) Cite source chunks when using uploaded documents.

Output format:
- Today's objective
- 3 focused tasks
- 1 quick self-check quiz
- Weak-area flag (if any)
- Next session plan
```

### Agent-specific short prompts
- **Analyzer prompt**: extract concepts, prerequisites, and exam/interview relevance.
- **Generator prompt**: produce concise explanations + exercises with answers.
- **Scheduler prompt**: allocate topics by deadline pressure and weak-area score.
- **Progress Tracker prompt**: summarize performance trend and reprioritize top 2 weak topics.
