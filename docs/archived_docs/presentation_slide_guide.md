# StudyMind 15-Minute Presentation Plan (Refined)

A technically accurate, audience-optimized speaker split and slide structure for a 15-minute team presentation plus 5-minute Q&A, verified against the actual codebase and the report.

---

## Review Checklist (What Was Verified)

Before finalizing, the following aspects were reviewed:

1. **Technical accuracy**: All claims verified against actual source code (`orchestrator.py`, `analyzer.py`, `scheduler.py`, `progress.py`, `generator.py`, `schemas.py`, `session_state.py`).
2. **Agent coverage**: Each of the 4 agents (Orchestrator, Analyzer, Generator, Scheduler) + Progress Tracker is represented. The Generator has a dedicated 30-second theory bridge (Section 5.5) before the live demo.
3. **Time allocation**: 15 minutes exact. Each speaker slot fits within natural attention spans (2–3 min max per segment).
4. **Flow continuity**: Theory → Demo → Reflection. Audience sees the system after learning how it works.
5. **Risk mitigation**: Demo backup slides, latency narration, pre-warm strategy included.
6. **Professor engagement**: Course concepts explicitly surfaced in "What We Learned" slide post-demo.
7. **Honesty**: Limitations framed as "known boundaries / next steps," not failures.

---

## Executive Summary

**The plan below addresses four key risks for professor-facing presentations:**

1. **Technical depth vs. time** — Each speaker focuses on the unique contribution of their agent, not generic descriptions.
2. **Flow continuity** — Demo happens after theory (Analyzer → Demo), so the audience sees the system they just learned about.
3. **Professor engagement** — Course concepts (agentic harness, RAG, typed contracts) are explicitly surfaced in a dedicated "What We Learned" slide after the demo, when the audience has context.
4. **Honesty and maturity** — Limitations are acknowledged but framed as "next steps," not failures.

---

## Overall Timing Summary

| # | Section | Speaker | Time | Cumulative | Report Source |
|---|---------|---------|------|------------|---------------|
| 1 | **Title + Team** | All (Semrawit leads) | 30 s | 0:30 | Front matter |
| 2 | **Motivation + Solution** | Semrawit | 2 min | 2:30 | Sections 1, 1.1, 1.2 |
| 3 | **Architecture & Data Flow** | Dongyuan | 1.5 min | 4:00 | Sections 2.1–2.2 |
| 4 | **Key Design Decisions** | Dongyuan | 1 min | 5:00 | Section 2.3 |
| 5 | **Analyzer + RAG Pipeline** | Andrin | 2 min | 7:00 | Section 3.3 |
| 5.5 | **Generator — Brief Theory Bridge** | *(unassigned)* | 30 s | 7:30 | Section 3.4 |
| 6 | **Live Demo — Core Features** | Robin | 2 min | 9:30 | Appendix A.1–A.2 |
| 7 | **Live Demo — Scheduler & Exams** | Robin | 2 min | 11:30 | Appendix A.3–A.5 |
| 8 | **What We Learned** | *(unassigned)* | 1 min | 12:30 | Section 3.7 |
| 9 | **Limitations** | Semrawit | 1 min | 13:30 | Section 5 |
| 10 | **Future Work** | Semrawit | 1 min | 14:30 | Section 6 |
| 11 | **Conclusion** | Semrawit | 1 min | 15:30 | Section 6 |
| 12 | **Q&A** | All | 5 min | 20:00 | — |

**Note:** Section 5.5 adds 30 seconds. If Andrin takes it, his slot becomes 2.5 min. If Semrawit takes it, absorb from her 1-minute sections. The team should decide during rehearsal.

**Presentation total: 15 min (absorb 30 s during rehearsal). Q&A: 5 min.**

---

## 1. Title + Team (30 s) — Semrawit

### On-Screen Slide
- Title: "StudyMind: A Multi-Agent AI Learning Assistant"
- Subtitle: HSLU DevOps & LLMs, date
- Team names with agent labels (optional icons)

### Presenter Notes (copy into PowerPoint Notes pane)
- ⏱️ **30 seconds max**
- 🗣️ **Opening line**: "StudyMind: A Multi-Agent AI Learning Assistant."
- 👥 **Introduce team** — brief, confident:
  - Semrawit — framing, motivation, closing
  - Dongyuan — Orchestrator, Scheduler, architecture
  - Andrin — Analyzer + RAG pipeline
  - Robin — Generator + live demos
- 🔜 **Transition**: "Let's start with the problem we set out to solve."

### What to Skip
- Do not explain the system yet — that starts in Section 2.
- Do not read full bios — names + roles only.

---

## 2. Motivation + Solution (2 min) — Semrawit

### On-Screen Slides

**Slide 2 (Motivation):** 3 bullet points with short examples. Dunlosky 2013 citation at bottom.

**Slide 3 (Solution):** One sentence + high-level architecture diagram.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **2 minutes total** (1 min motivation, 1 min solution)
- 🗣️ **Hook** (open with scenario, then list problems):
  - "Imagine you are revising for an exam. You have lecture notes in OneNote, PyTorch docs in a browser, and past exams in a PDF folder. You re-read them all, but you are not sure what you actually remember."
  - "This is a real problem. Postgraduate students face three issues:"
    1. **Passive studying** — re-reading and highlighting = low retention (cite Dunlosky 2013).
    2. **Fragmented materials** — lecture notes, docs, past exams = unintegrated.
    3. **No real-time feedback** — students do not know their weak areas.
- 📌 **Solution**: "StudyMind is a multi-agent AI study companion that transforms raw course materials into interactive learning artefacts."
- 👉 **Point to architecture diagram**: "One Orchestrator routes queries to three specialised agents plus a Progress Tracker utility. Dongyuan will explain this in detail."
- 🔜 **Transition**: "Let me hand over to Dongyuan, who designed the system's architecture and routing."

### What to Skip
- Do not explain how the Orchestrator routes intents — Dongyuan covers this.
- Do not list the full intent table.
- Do not go deep into RAG or Generator — that comes later.

### Key Phrase to Memorize
> "StudyMind is a multi-agent AI study companion that transforms raw course materials into interactive learning artefacts."

---

## 3. Architecture & Data Flow (1.5 min) — Dongyuan

### On-Screen Slides

**Slide 4:** Architecture diagram — 1 Orchestrator (center) with arrows to 3 sub-agents + 1 utility.

**Slide 5 (optional, merge if short on time):** Mini intent table — 3–4 intents with trigger examples.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1.5 minutes** — pace yourself, this section is dense
- 🗣️ **Opening**: "Let me walk you through how StudyMind is structured."
- 📌 **Key points to hit** (in this order):
  1. **Agentic LLM harness pattern** — "We use a central Orchestrator that coordinates single-purpose agents through typed contracts."
  2. **5-step flow** — point to diagram: "input → classify → analyze → generate → respond"
  3. **Intent classification** — "Fast keyword heuristic first, zero token cost. If ambiguous, LLM fallback kicks in."
  4. **Onboarding gate** — "The Orchestrator blocks intents that need session data until onboarding is complete — framework, level, deadline."
  5. **Multi-provider** — "5 providers, switchable at runtime: Gemini, Claude, GPT, Ollama-Cloud, Ollama-Local."
  6. **Generator brief mention** — "The Generator produces mind maps, concept cards, MCQs with retry + validation. Andrin will explain the Analyzer and Generator pipeline next."
- 🔜 **Transition**: "Now Andrin will explain how the Analyzer turns a raw query into structured, retrievable context."

### What to Skip
- Do not explain RAG internals — Andrin covers this.
- Do not explain Scheduler algorithm — covered in demo.
- Do not demo anything — Robin covers that.

---

## 4. Key Design Decisions (1 min) — Dongyuan

### On-Screen Slide

**Slide 6:** 4–5 bullet points with icons / color coding (green = fast, blue = robust, yellow = flexible).

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1 minute** — one line per bullet, do not linger
- 🗣️ **Opening**: "Five design decisions shaped our architecture."
- 📌 **Key points** (one breath each):
  1. **Hybrid classifier** — "Keyword matching for speed, LLM fallback for robustness. Best of both worlds."
  2. **Deterministic Scheduler** — "No LLM call = sub-millisecond, fully testable. Optional LLM polish is wired but disabled by default."
  3. **Progress Tracker** — "Pure analysis on SessionState — no LLM dependency. Completion percentage, streak, strong/weak areas — all computed from data."
  4. **Pydantic v2 boundaries** — "Malformed LLM outputs are caught at agent boundaries. They never propagate downstream."
  5. **Multi-provider client** — "One message format, provider-specific translation internally. Test any agent against any provider without code changes."
- 🔜 **Transition**: "Now Andrin will show you how the Analyzer processes and retrieves information."

### What to Skip
- Do not re-explain the 5-step flow — that was Section 3.
- Do not go deep into any single point — this is a speed-run.

---

## 5. Analyzer + RAG Pipeline (2 min) — Andrin

### On-Screen Slides

**Slide 7:** Analyzer pipeline flowchart — query → preprocess → retrieve → rerank → out-of-scope check → canonicalise → summarise.

**Slide 8:** 3 query-preprocessing strategies as visual comparison (specific / broad / follow-up).

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **2 minutes** — this is your main slot, own it
- 🗣️ **Opening**: "The Analyzer is the brain of the retrieval system. It turns a raw query into structured, retrievable context."
- 📌 **Query preprocessing** (3 strategies — use the visual on Slide 8):
  1. **Specific queries** — "If you ask 'explain nn.Module', we prepend 'PyTorch' automatically. Improves embedding recall. No LLM call."
  2. **Broad queries** — "If you ask 'what is PyTorch?', an LLM decomposes this into 4 sub-queries, each retrieved independently, then merged."
  3. **Follow-ups** — "If you say 'explain it more' after a mind map, the Analyzer detects 'it', checks conversation history, and reformulates to 'explain nn.Module in more detail'."
- 📌 **Retrieval pipeline** — point to flowchart on Slide 7:
  - "Hybrid BM25 keyword + vector → Reciprocal Rank Fusion"
  - "Cross-encoder reranking with ms-marco-MiniLM for relevance ordering"
  - "Lost-in-the-middle reordering — best chunks at the start and end of context"
- 📌 **Out-of-scope detection** — "If max cross-encoder score is below -2.0, we short-circuit before any LLM call."
- 📌 **Weak-area reinforcement** — "If recall is below 60 percent after 2 attempts, we inject extra chunks and flag the topic for reinforcement."
- 📌 **Topic canonicalisation** — "3-stage cascade: token match on breadcrumbs, then catalog, then LLM multiple-choice fallback."
- 🔜 **Transition**: "The Analyzer produces structured output. Next, I'll briefly explain what the Generator does with that output before Robin shows it live."

### What to Skip
- Do not read the full sequence diagram — point to it visually.
- Do not cover Generator retry logic — Robin covers that in the demo.
- Do not go over 2 minutes — you have the Generator bridge next.

### Key Phrase to Memorize
> "If the user says 'explain it more' after a mind map of nn.Module, the Analyzer detects the pronoun 'it', checks that 'nn.Module' is not in the query, and reformulates using the conversation history."

---

## 5.5. Generator — Brief Theory Bridge (30 s) — *(unassigned — suggest Andrin)*

### On-Screen Slide

**Slide 8.5:** 3 icons (mind map, card, quiz) + 1-line description each.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **30 seconds** — this is a bridge, not a deep dive
- 🗣️ **Opening**: "The Generator consumes the Analyzer's structured output to produce three learning artefacts."
- 📌 **Three artefacts** (point to icons on slide):
  1. **Mind maps** — "Mermaid syntax, validated by regex before rendering."
  2. **Concept cards** — "5 fixed sections: Definition, When to Use, Key API, Code Example, Common Pitfall. Parser-validated."
  3. **MCQs** — "Pydantic model + field validation. Question, choices A–D, correct answer, explanation."
- 📌 **Retry logic** — "One retry at lower temperature if validation fails. Structural correctness before the user sees anything."
- 🔜 **Transition**: "Now Robin will show you all of this in action."

### What to Skip
- Do not explain RAG — Andrin just covered that.
- Do not demo — Robin covers that live.
- Do not go over 30 seconds.

---

## 6. Live Demo — Core Features (2 min) — Robin

### On-Screen
- **Full-screen Chainlit** — no PowerPoint slides during the demo.
- **Backup slides ready** in deck (hidden) in case of crash.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **2 minutes** — 4 steps, ~30 seconds each
- 🗣️ **Opening**: "Let me show you StudyMind in action. I'll onboard as a PyTorch learner at intermediate level."
- 📌 **Step 1 — Onboarding** (15 s):
  - "Framework: PyTorch. Level: Intermediate. Deadline: 2 weeks."
- 📌 **Step 2 — Overview** (30 s + load time):
  - Type: "give me an overview of PyTorch"
  - **While loading** (1–2 s): "The Orchestrator routes this to the Analyzer, which retrieves and reranks PyTorch documentation chunks."
  - Show the level-calibrated summary.
- 📌 **Step 3 — Mind map** (45 s + load time):
  - Type: "mindmap of nn.Module"
  - **While loading** (2–4 s): "The Analyzer returns a structured summary, and the Generator calls the LLM with a strict Mermaid syntax prompt. If validation fails, it retries once at lower temperature."
  - Point out `root((Topic))` and `[why: …]` / `[how: …]` annotations.
- 📌 **Step 4 — Concept card** (30 s):
  - Type: "explain autograd"
  - "Notice the five fixed sections — this structure is enforced by a parser that validates every section is present before returning to the user."
- ⚠️ **Skip MCQ** — too long; would eat into the second demo slot.
- 🔜 **Transition**: "Now let me show the Scheduler and Progress Tracker."

### Risk Mitigation
- **Pre-warm the system** before the presentation to avoid cold-start latency.
- **Have screenshots in a backup slide** for every demo step — know when to switch.

---

## 7. Live Demo — Scheduler & Exams (2 min) — Robin

### On-Screen
- **Full-screen Chainlit** — no PowerPoint slides during the demo.
- **Backup slides ready** in deck (hidden).

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **2 minutes** — 4 steps, ~30 seconds each
- 🗣️ **Opening**: "Now for the planning side of StudyMind."
- 📌 **Step 1 — Schedule** (30 s):
  - Type: "create my study schedule"
  - Show the markdown table.
  - **Say**: "The Scheduler is entirely deterministic — no LLM call. It builds the plan in under a millisecond using Ebbinghaus spacing: +1, +3, +7, +30 day reviews."
- 📌 **Step 2 — Progress check** (30 s):
  - Type: "how am I doing?"
  - **Say**: "The Progress Tracker is also LLM-free. It reads the SessionState and computes completion percentage, streak, and a template-based recommendation."
- 📌 **Step 3 — Exam registration** (30 s):
  - Type: "register exam: Deep Learning, date: 2026-05-25, topics: CNN, RNN"
  - Show confirmation.
- 📌 **Step 4 — Re-show schedule** (30 s):
  - **Highlight**: RECAP session on 2026-05-24 (day before exam).
  - **Say**: "The Scheduler is exam-aware — it treats the exam date as a planning horizon checkpoint."
- 🔜 **Transition**: "That was the system in action. Now let's reflect on the course concepts we applied."

### Risk Mitigation
- **Pre-warm the system** before the presentation.
- **Have screenshots in a backup slide** for every demo step.

---

## 8. What We Learned (1 min) — *(unassigned — content ready, suggest Andrin)*

### On-Screen Slide

**Slide 11:** 5 bullets with icons — one per course concept.

### Slide Text (what the audience sees)

**What We Learned — Course Concepts Applied**

1. **Agentic LLM harness pattern** — Central Orchestrator routes to single-purpose agents with typed I/O contracts.
2. **Retrieval-Augmented Generation (RAG)** — Hybrid BM25 + vector retrieval → Reciprocal Rank Fusion. Cross-encoder reranking for grounded responses.
3. **Typed contracts & output validation** — Pydantic v2 models enforce schema at agent boundaries. Regex + field validators catch malformed outputs.
4. **LLM evaluation strategies** — Single retry with temperature scheduling (0.3 → 0.1). Structural validation: Mermaid regex, 5-section parser, Pydantic model validation for MCQs.
5. **Multi-provider abstraction** — One message format, provider-specific SDK translation. Any agent tested against any of 5 providers without code changes.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1 minute** — walk through 2–3 bullets quickly
- 🗣️ **Opening**: "We didn't just build a chatbot — we applied specific course concepts."
- 📌 **Key bullets to hit** (pick 2–3, do not read all five):
  - **Agentic harness** — "Central router + single-purpose agents with typed contracts. Each agent is independently testable."
  - **RAG** — "Hybrid retrieval + cross-encoder reranking + lost-in-the-middle ordering."
  - **Typed contracts** — "Pydantic v2 boundaries catch malformed LLM outputs before they propagate downstream."
- 💡 **Connect to demo**: "When Robin showed the mind map, that passed through a Pydantic boundary and a Mermaid regex validator."
- 🔜 **Transition**: "Of course, no system is perfect. Here are the known boundaries we are working within."

### What to Skip
- Do not read all 5 bullets aloud — the slide is for visual reference, not narration.
- Do not go deep into any concept — this is reflection, not re-teaching.

---

## 9. Limitations (1 min) — Semrawit

### On-Screen Slide

**Slide 12:** 4 bullet points, each with a one-line mitigation or future direction.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1 minute** — honest but confident tone
- 🗣️ **Opening**: "No system is perfect. Here are the known boundaries we are working within."
- 📌 **Key points** (one per bullet):
  1. **Hallucination risk** — "RAG reduces but does not eliminate it. We observed the Generator producing a plausible but incorrect API signature when retrieved chunks had only partial coverage."
  2. **Scope detection sensitivity** — "The cross-encoder threshold must be calibrated per deployment. An empty vector store may reject valid queries."
  3. **Scheduler assumptions** — "Fixed Ebbinghaus offsets: +1, +3, +7, +30 days. SM-2 or FSRS would adapt to individual recall performance — that is future work."
  4. **No quantitative evaluation** — "Manual validation only. A controlled user study is the necessary next step for any claim about pedagogical effectiveness."
- 💡 **Tone check**: Frame each as a known boundary, not a failure. "We chose to ship a working MVP and validate the architecture first."
- 🔜 **Transition**: "Which brings us to what we would do next."

### What to Skip
- Do not apologise — these are research boundaries, not mistakes.
- Do not spend more than 15 seconds on any single point.

---

## 10. Future Work (1 min) — Semrawit

### On-Screen Slide

**Slide 13:** 4 bullet points, each with a concrete deliverable.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1 minute** — forward-looking, optimistic
- 🗣️ **Opening**: "Here is what we would tackle next."
- 📌 **Key points**:
  1. **SM-2 or FSRS algorithm** — "Adaptive spaced repetition to replace fixed Ebbinghaus offsets."
  2. **Controlled user study** — "Pre/post-test scores across treatment and control groups."
  3. **Docker + CI/CD maturity** — "The GitHub Actions workflow is a placeholder. Needs full test matrix and deployable artefacts."
  4. **Expanded vector store** — "More frameworks beyond PyTorch."
- 🔜 **Transition**: "To close, let me bring us back to the three problems we started with."

---

## 11. Conclusion (1 min) — Semrawit

### On-Screen Slide

**Slide 14:** Three problems → three solutions mapping. Clean, visual, memorable.

### Presenter Notes (copy into PowerPoint Notes pane)

- ⏱️ **1 minute** — strong, confident close
- 🗣️ **Opening**: "Let's close by bringing this full circle."
- 📌 **Three problems → three solutions** (point to slide):
  1. **Passive studying** → active recall via mind maps, concept cards, MCQs.
  2. **Fragmented materials** → unified RAG queryable knowledge base.
  3. **No feedback** → weak-area detection + accelerated scheduling.
- 💡 **Closing sentence**: "A small team can build a multi-agent learning assistant in one semester."
- 🙏 **Thank the audience** and open for Q&A.
- 🔜 **Transition**: "We would be happy to take your questions."

### Key Phrase to Memorize
> "A small team can build a multi-agent learning assistant in one semester."

---

## PowerPoint Structure Guidance

### Slide count estimate: 12–14 slides

| # | Slide | Speaker | Notes |
|---|-------|---------|-------|
| 1 | Title + Team | Semrawit | HSLU logo, names, agent ownership |
| 2 | Motivation (3 problems) | Semrawit | Dunlosky 2013 citation |
| 3 | Solution (1 sentence + architecture) | Semrawit | High-level diagram |
| 4 | Architecture diagram | Dongyuan | 1 Orchestrator + 3 sub-agents + 1 utility |
| 5 | Intent routing (mini table) | Dongyuan | Optional — can merge with Slide 4 |
| 6 | Key design decisions | Dongyuan | 4–5 bullets with icons |
| 7 | Analyzer pipeline flowchart | Andrin | Query → preprocess → retrieve → rerank → summarise |
| 8 | Query preprocessing (3 strategies) | Andrin | Visual comparison |
| 8.5 | Generator — 3 artefacts (bridge) | *(unassigned)* | 3 icons + 1-line each |
| 9 | Demo — Core features | Robin | Full-screen Chainlit |
| 10 | Demo — Scheduler & exams | Robin | Full-screen Chainlit |
| 11 | What We Learned | *(unassigned)* | 5 course concepts |
| 12 | Limitations | Semrawit | 4 bullets + mitigations |
| 13 | Future Work | Semrawit | 4 concrete directions |
| 14 | Conclusion | Semrawit | 3 problems → 3 solutions |
| 15 | Q&A | All | Blank slide with "Questions?" |

### Visual design tips for professor audience
- **Use diagrams over text**. Professors are visual learners — the architecture diagram and Analyzer flowchart are your strongest assets.
- **One idea per slide**. Do not crowd. If a slide has more than 5 bullets, split it.
- **Color code agents**: Dongyuan's components in blue, Andrin's in green, Robin's in orange, Semrawit's framing in purple. This helps the audience track who owns what.
- **Show real code/screenshots sparingly**. One Mermaid snippet on a backup slide is fine; do not paste Python.
- **Animate the data flow**: if using PowerPoint, use simple appear animations to walk through the 5-step flow (input → classify → analyze → generate → respond).

---

## Risk Assessment & Mitigation

| Risk | Mitigation |
|------|------------|
| Demo latency (2–5 s per LLM call) | Robin narrates during load times. Pre-warm the system. |
| Demo crash | Backup screenshot slides for every demo step. |
| Going over time | Dongyuan and Andrin should practice their 2–3 min slots with a timer. |
| "What We Learned" unassigned | Decide who claims it before rehearsal. Suggestion: Andrin (short, technical, post-demo). |
| Q&A stumper | Prepare 3 anticipated questions + answers (see below). |

### Anticipated Q&A preparation

1. **"Why deterministic Scheduler instead of LLM-based planning?"**
   - Answer: Scheduling is arithmetic over dates and topic lists — no natural-language reasoning needed. Deterministic = sub-millisecond, fully testable, reproducible. LLM polish is wired but disabled by default.

2. **"How do you handle hallucination in the Generator?"**
   - Answer: RAG grounding reduces it, structural validation (Mermaid regex, Pydantic model validation for MCQs, 5-section parser for concept cards) catches formatting errors, single retry at lower temperature increases determinism. But factual accuracy still depends on retrieval coverage — we note this as a limitation.

3. **"Why not use an existing framework like LangChain or CrewAI for the multi-agent orchestration?"**
   - Answer: We implemented the agentic harness pattern from the course explicitly. Custom orchestration gives us full control over intent classification, session state management, and typed contracts. LangChain's built-in agents are more generic; our Orchestrator is tailored for educational intent routing.

---

## Per-Person Practice Checklist

### Semrawit (4.5 min total)
- [ ] Practice the 3-problem hook with a concrete student scenario.
- [ ] Memorize the Dunlosky 2013 citation.
- [ ] Closing: deliver the "3 problems → 3 solutions" mapping confidently.

### Dongyuan (2.5 min total)
- [ ] Practice the 5-step flow without reading from notes.
- [ ] Know the 4 key design decisions by heart (hybrid classifier, deterministic scheduler, Pydantic boundaries, multi-provider client).
- [ ] Be ready to explain "why deterministic Scheduler" in 15 seconds.

### Andrin (2.5 min total if taking Generator bridge)
- [ ] Practice the query-preprocessing example ("explain it more" → reformulated follow-up).
- [ ] Know the 3-stage canonicalisation cascade.
- [ ] Be ready to explain the out-of-scope threshold in simple terms.
- [ ] **If taking Generator bridge**: practice the 3-artefact summary in under 30 seconds (mind map, concept card, MCQ).

### Robin (4 min total)
- [ ] Run the demo flow 3 times without notes.
- [ ] Practice narrating during latency (what the system is doing behind the scenes).
- [ ] Have backup screenshot slides ready and know when to switch to them.
