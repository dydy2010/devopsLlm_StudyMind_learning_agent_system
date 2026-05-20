# Presentation Slide Guide

> This appendix maps the report sections directly to a 15-minute presentation structure (plus 5-minute Q&A). Each bullet below corresponds to one or two slides. Speaker notes are included.

## Slide Deck Outline (~15 min)

| # | Topic | Source in Report | Time | Speaker Notes |
|---|-------|-----------------|------|---------------|
| 1 | **Title + Team** | Front matter | 30s | Introduce team members and their agent ownership. |
| 2 | **Motivation** | Section 1 | 1.5 min | Hook with the three problems (passive studying, fragmented materials, no feedback). Cite Dunlosky 2013. |
| 3 | **Proposed Solution** | Section 1.2 | 1 min | One sentence: "StudyMind is a multi-agent AI study companion." Show the architecture diagram. |
| 4 | **Architecture & Data Flow** | Section 2.1–2.2 | 2 min | Walk through the 4 sub-agents + 1 utility (Progress Tracker) + the 5-step flowchart: input → classify → analyze → generate → respond. Emphasize Orchestrator as the router. |
| 5 | **Key Design Decisions** | Section 2.3 | 1 min | Hybrid classifier, deterministic scheduler (no LLM = fast + testable), provider-agnostic LLM client. |
| 6 | **Live Demo — Core Features** | Section 4.1, Flows 1–2 | 2.5 min | One continuous demo: overview → mindmap → concept card. No MCQ (takes too long). |
| 7 | **Live Demo — Scheduler & Exams** | Section 4.1, Flows 3–5 | 2 min | One continuous demo: schedule → progress check → register exam → show auto-inserted RECAP. |
| 8 | **What We Learned** | Section 3.7 | 1.5 min | **NEW.** Course concepts applied: agentic harness, RAG, typed contracts, multi-agent orchestration, LLM evaluation strategies. |
| 9 | **Test Coverage** | Section 4.2 | 1 min | Mention 91+ unit tests, all passing. Show the coverage table. |
| 10 | **Limitations** | Section 5 | 1 min | Be brief and honest: hallucinations, scope lock-in, scheduler assumptions, quantitative eval missing. |
| 11 | **Future Work** | Section 6 | 1 min | SM-2/FSRS algorithm, user study, Docker deployment, model optimization. |
| 12 | **Conclusion** | Section 6 | 30s | "A small team can build a multi-agent learning assistant in one semester." |
| 13 | **Q&A** | — | 5 min | Open floor. |

## Who Speaks When (Team Split)

- **Semrawit** (Slides 2–3): Motivation + Solution overview.
- **Dongyuan** (Slides 4–5): Architecture & Data Flow, Key Design Decisions — orchestrator, scheduler, typed contracts.
- **Robin** (Slides 6–7): All live demos — core features (overview, mindmap, concept card) + scheduler/exam flow.
- **Andrin** (Slide 8): What We Learned — course concepts applied (agentic harness, RAG, provider abstraction, testing).
- **Semrawit** (Slides 9–12): Test coverage, Limitations, Future Work, Conclusion.
- **All** (Slide 13): Q&A.

## Quick-Extract Commands for Slides

If you are building slides in Markdown (e.g. Marp, Slidev, or Pandoc):

```bash
# Extract all presentation-marked blocks
grep -A 20 "Presentation slide material" docs/StudyMind.md

# Extract the demonstration table
grep -A 30 "Flow 1" docs/StudyMind.md
```
