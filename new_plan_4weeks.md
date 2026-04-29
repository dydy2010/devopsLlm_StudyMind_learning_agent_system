# StudyMind — Reviewed Project Overview (DevOps + LLM)

## 1) Project Positioning (Reviewed)

StudyMind is an AI-powered study companion focused on **technical upskilling under a deadline**.

Instead of positioning it as a generic student app, we position it as:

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

### Primary demo scenario
- Learn PyTorch fundamentals by a fixed deadline using uploaded official documentation.

---

## 5) Architecture

### Agents
- **Orchestrator**: receives requests, routes tasks, combines outputs.
- **Analyzer**: ingests and indexes docs with RAG, extracts core topics.
- **Generator**: creates concise summaries and practice tasks.
- **Scheduler (lightweight module v1)**: builds and updates a timeline based on deadline + performance.
- **Progress Tracker (lightweight module v1)**: tracks results and flags weak areas for reprioritization.

### Optional functions (if time permits)
- Additional study modes (self-explain, tricky exam-style questions).
- Advanced spaced repetition optimization beyond basic rules.
- Rich trend analytics and personalized mastery scoring.
- Full local-model performance optimization for larger context/materials.
- Deployer/Monitor automation beyond basic reproducible setup.

### Interface and backend
- **FastAPI** backend for orchestration endpoints.
- **React** dashboard/chat UI.
- Local or hosted LLM backend via OpenAI-compatible API.

### Optional DevOps layer (lightweight)
- Containerization with Podman/Docker.
- Basic health checks/logging for reproducible demo.

### System architecture and flow (diagram)

```mermaid
flowchart TD
    A[Student UI\nReact Dashboard + Chat] --> B[FastAPI API Layer]
    B --> C[Orchestrator]

    C --> D[Analyzer\nRAG ingestion + retrieval]
    C --> E[Generator\nsummary + one study mode]
    C --> F[Scheduler v1\nrule-based planning]
    C --> G[Progress Tracker v1\nweak-topic detection]

    D <--> H[(Vector DB)]
    D <--> I[(Document Store)]
    F --> J[(Study Plan Store)]
    G --> K[(Progress Store)]

    C --> L[LLM Backend Adapter\nOpenAI-compatible]
    L --> M[Model Provider\nLocal llama.cpp or hosted API]

    G --> C
    F --> C
    C --> A
```

### Runtime flow (step-by-step)

```mermaid
flowchart LR
    U[User sets framework + deadline] --> R[Analyzer indexes docs with RAG]
    R --> G1[Generator creates study tasks]
    G1 --> S[User completes one study mode]
    S --> P[Progress Tracker updates weak topics]
    P --> Q[Scheduler updates next session]
    Q --> O[Orchestrator reprioritizes plan]
    O --> N[Next tasks returned to user]
```

---

## 6) Why this still fits DevOps + LLM

The key DevOps connection is **engineering upskilling as an operational capability**:
- teams frequently need to ramp up on new frameworks/tools quickly,
- StudyMind provides structured, measurable, deadline-driven learning support,
- this can reduce onboarding and transition time in real engineering workflows.

So the project is not "deployment automation" DevOps, but **human-capability automation for engineering workflows**, enabled by LLM agents.

---

## 7) Implementation Plan (4 weeks, 4 people)

### Week 1: Foundation
- Define schema for user goal, deadline, and progress.
- Build LLM backend abstraction and prompt contracts.
- Set up RAG ingestion pipeline.

### Week 2: Core learning loop
- Implement Analyzer and Generator.
- Implement Orchestrator routing and response streaming.
- Deliver first end-to-end path: docs -> summary -> one study mode.

### Week 3: Adaptation + UI
- Implement Scheduler as a rule-based v1 module (deadline-aware planning).
- Implement Progress Tracker as a lightweight v1 module with weak-area detection.
- Add reprioritization loop in Orchestrator.
- Build a minimal usable dashboard/chat interface.

### Week 4: Evaluation and polish
- Usability polish in dashboard/chat flow.
- Run lightweight `promptfoo` checks for Analyzer/Generator/Scheduler outputs.
- Evaluate with framework-learning scenario (for example PyTorch).
- Prepare report, limitations, and final demo.

### Milestone 2 deliverables and time allocation (explicit)
- **10-page report**: reserve ~30% of total Week 4 team effort.
  - Structure: introduction, architecture, implementation, evaluation metrics/results, limitations, conclusion.
- **Presentation (15 min) + Q&A (5 min)**: reserve ~15% of total Week 4 team effort.
  - Include one stable live/demo scenario and one fallback recording.
- **Final stabilization and bug fixing**: reserve ~55% of total Week 4 team effort.

This split ensures report and presentation are planned deliverables, not last-minute tasks.

### Explicit out-of-scope for 4-week MVP
- Multi-framework benchmarking.
- Complex multi-user collaboration features.
- Broad model fine-tuning experiments.

---

## 8) Evaluation Plan

Evaluate across the course dimensions using concrete MVP metrics:

### Functionality (does it work end-to-end?)
- **E2E success rate**: successful runs / 10 scripted runs of the main scenario (target: >= 8/10).
- **API stability**: non-error responses / total API calls during demo test set (target: >= 95%).

### Utility (is it helpful for learning?)
- **Exercise usefulness score**: average 1-5 rating after each session (target: >= 3.5/5).
- **Content correctness**: correct study items / 20 sampled items checked against cited source chunks (target: >= 80%).

### Usability (is it easy to use?)
- **Time-to-first-plan**: time from upload to first generated study plan (target: <= 3 minutes median).
- **Workflow clarity score**: average 1-5 rating on "easy to understand next step" (target: >= 3.5/5).

### Analysis (quality + behavior)
- **Retrieval concept hit@3**: expected concept appears in top-3 retrieved chunks for 20 queries (target: >= 70%).
- **Adaptation accuracy**: when weak topic is injected, next plan prioritizes it in top-2 topics (target: >= 8/10 cases).
- **Response latency**: p95 response time for generation calls (target: <= 10 seconds on chosen setup).

### Prompt evaluation support (brief)
- Use `promptfoo` with a small fixed test set (8–12 cases) for repeatable prompt checks.
- Focus checks on: format compliance, source grounding/citation presence, and weak-topic adaptation behavior.
- Keep this lightweight for MVP (module-level checks, not full end-to-end automation).

### Lightweight tools/frameworks to implement this quickly
- `promptfoo`: module-level prompt regression checks.
- `pytest` + FastAPI `TestClient`: endpoint/functionality checks.
- Simple CSV/JSON logs + one notebook/script: compute metrics and create summary tables.

---

## Appendix A —  special "framework-learning skill" prompt?

### Why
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
- Today’s objective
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

