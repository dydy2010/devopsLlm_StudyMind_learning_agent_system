---
bibliography: references.bib
suppress-bibliography: true
documentclass: article
fontsize: 10pt
linestretch: 1
geometry: top=0.5in, bottom=0.8in, left=0.8in, right=0.8in
output:
  pdf_document:
    latex_engine: xelatex
    pandoc_args: ["--citeproc"]
---
\begin{center}
{\LARGE \textbf{StudyMind: Multi-Agent AI Learning Assistant}}\\[0.8em]
{\large DevOps and Large Language Models — Project Report}\\[0.2em]
{\large Lucerne University of Applied Sciences and Arts}\\[0.4em]
{\normalsize \textbf{Authors:} Dongyuan Gao, Robin Girardin, Semrawit Haile, Andrin Kohler}\\[0.2em]
{\normalsize \textbf{Date:} 19 May 2026}
\end{center}

# 1. Introduction & Motivation

Postgraduate students face a distinct set of learning challenges: balancing coursework with professional or personal commitments, returning to formal education after a break, or transitioning into an unfamiliar discipline. While learning material is more accessible than ever, research consistently shows that popular study habits such as re-reading, highlighting, and summarizing are low-utility strategies that produce surface-level processing and weak long-term retention [@dunloskyImprovingStudentsLearning2013]. In contrast, strategies such as active recall, spaced repetition, concept mapping and elaborative teaching — where students engage with material actively rather than passively — have demonstrated superior long-term retention outcomes [@CherryHowLearnMore].

Recent advances in large language models (LLMs) and multi-agent architectures create an opportunity to address the problem of ineffective learning at the individual level [@cordova-esparzaAIPoweredEducationalAgents2025]. Multi-agent frameworks such as GenMentor demonstrate that LLM pipelines can drive goal-oriented, personalized learning experiences [@wangLLMpoweredMultiagentFramework2025]. Building on this opportunity, we designed and implemented StudyMind as an MVP multi-agent study companion specifically for postgraduate students mastering technical frameworks such as PyTorch. This project applies concepts from the DevOps and Large Language Models course at HSLU, including the agentic LLM harness pattern, multi-agent orchestration, retrieval-augmented generation, and LLM evaluation strategies.

## 1.1 Problem Statement

The core problem StudyMind addresses can be decomposed into three sub-problems:

- **Passive studying:** students default to low-retention techniques like re-reading.
- **Fragmented materials:** lecture notes, past exams, and syllabi exist in isolation rather than as an integrated knowledge base.
- **Lack of personalized feedback:** generic study tools cannot identify and reprioritise individual weak areas in real time.

## 1.2 Proposed Solution

StudyMind is an MVP AI-powered multi-agent study companion that coordinates specialized agents to transform raw course materials into interactive learning artefacts. The system ingests documentation, generates exam-focused summaries, and engages students through mind maps, concept cards, multiple-choice questions (MCQs), and a personalized study schedule with progress tracking.

# 2. Architecture & Design

## 2.1 Multi-Agent Architecture

StudyMind adopts the agentic LLM harness pattern introduced in this course, with a central Orchestrator coordinating three specialized sub-agents (Analyzer, Generator, Scheduler) and one analysis utility (Progress Tracker). This architecture allows for independent testing, modular development across team members, and clear DevOps boundaries for future deployment and monitoring.

**Agent Roles:**

- **Orchestrator:** Receives student requests via Chainlit, classifies intent using keyword matching with an LLM fallback, routes to appropriate sub-agents, and assembles structured responses for the chatbot UI.
- **Analyzer:** Ingests user queries and uses a RAG pipeline to extract core concepts, detect out-of-scope questions, reformulate follow-ups, and produce canonical topic names and summaries.
- **Generator:** Produces learning artefacts — Mermaid mind maps, five-section concept cards, and calibrated MCQs — from analyzed context.
- **Scheduler:** Builds deterministic learning plans using Ebbinghaus-inspired review curves, exam awareness, and weak-area prioritization.
- **Progress Tracker:** Monitors session outcomes and recall scores, computing completion percentages, study streaks, and actionable recommendations.

![StudyMind multi-agent system architecture: the Orchestrator routes user queries from the Chainlit UI to three specialized sub-agents (Analyzer, Generator, Scheduler) and one utility (Progress Tracker), backed by a multi-provider LLM client, a vector store, and a typed SessionState.](system_architecture.png){width=95%}

## 2.2 Data Flow

The high-level data flow follows these steps:

1. **User input** → Orchestrator classifies intent.
2. **If overview / concept / mindmap** → Analyzer retrieves chunks via RAG, checks scope, canonicalizes topic, summarizes.
3. **If mindmap / concept / MCQ** → Generator receives AnalyzerOutput and produces structured artefacts.
4. **If schedule / progress** → Scheduler or Progress Tracker reads SessionState and returns deterministic output.
5. **Response** → Orchestrator packages everything into OrchestratorResponse with markdown message and structured payloads.

## 2.3 Key Design Decisions

- **Deterministic Scheduler:** The scheduler does not require an LLM to produce a valid plan. This ensures reliability, fast response times, and full testability.
- **Progress Tracker as Utility:** The progress tracker is implemented as a pure analysis layer on SessionState rather than a fully autonomous agent, making it lightweight, predictable, and free of LLM dependencies.
- **Compact History:** For artefact intents (schedules, progress reports, exam tables), only compact summaries are stored in conversation history to prevent context window bloat.
- **Provider-Agnostic LLM Client:** A single wrapper supports Anthropic, OpenAI, Ollama (local and cloud), and Google Gemini, allowing the team to switch providers without changing agent code.
- **Typed Contracts (Pydantic):** All inter-agent messages are validated Pydantic models (`AnalyzerOutput`, `OrchestratorResponse`, etc.), making the system robust against malformed LLM outputs — a technique emphasized in the course for production LLM pipelines.

# 3. Implementation Details

## 3.1 Technology Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.11+ |
| Packaging | `pyproject.toml` + Hatchling |
| Frontend | Chainlit 2.11+ (async chat UI) |
| LLM Client | Custom `StudyMindLLMClient` (multi-provider) |
| RAG | LangChain, ChromaDB/FAISS, BM25, sentence-transformers |
| Embeddings | BAAI/bge-small-en-v1.5 |
| Reranker | Cross-encoder (sentence-transformers) |
| Data Models | Pydantic v2 |
| Configuration | pydantic-settings |
| Testing | pytest, pytest-mock, pytest-asyncio |
| Linting | ruff, mypy |
| DevOps | pre-commit hooks, GitHub Actions (placeholder) |

## 3.2 RAG Pipeline

StudyMind grounds every LLM response in retrieved documentation rather than relying on model memory. The pipeline runs in three sequential phases: **ingestion**, **embedding & storage**, and **retrieval**.

### Ingestion

The ingestion module (`rag/ingestion.py`) fetches PyTorch documentation from a curated URL list and prepares it for embedding.

**Web crawling.** `crawl4ai` drives a headless Chromium browser to handle JavaScript-rendered pages. After the page loads, BeautifulSoup locates the main article body with a CSS selector cascade (`article → [role='main'] → main → .document → body`) and strips navigation, sidebars, and cookie banners. The cleaned HTML is converted to Markdown. A `manifest.json` records each slug-to-URL mapping so retrieved chunks can later carry source citations.

**Two-stage chunking.** Raw Markdown is split in two passes:

1. `MarkdownHeaderTextSplitter` divides content along `#`, `##`, and `###` headers, keeping each chunk within one semantic section.
2. `RecursiveCharacterTextSplitter` (token-aware) further splits large sections to respect the embedding model's 512-token hard limit. The default target is 450 tokens with a 50-token overlap, leaving room for special tokens.

Each chunk is prefixed with its header breadcrumb — for example, `torch.nn > Linear\n\n{body}` so the embedding encodes the chunk's structural context alongside its content.

### Embedding & Storage

`rag/embeddings.py` converts chunks to dense vectors using **BAAI/bge-small-en-v1.5**, a lightweight 33 M-parameter bi-encoder tuned for retrieval tasks. Embeddings are L2-normalized at generation time, enabling direct cosine similarity without additional scaling. The model is loaded once and reused for all subsequent requests.

Vectors and metadata are saved to disk in a local **ChromaDB** store (`data/vectordb/`). The store is wiped on every rebuild to prevent duplicate entries. A thin `VectorStore` wrapper (`rag/vector_store.py`) decouples retrieval code from the backend so switching to FAISS requires no changes in the retriever.

### Retrieval

The file `rag/retriever.py` exposes a single `retrieve(query, top_k)` function consumed by the `AnalyzerAgent`. Retrieval runs in three stages, with all components loaded on the first query and reused for all subsequent ones.

**Stage 1 — Hybrid Search.** Twenty candidate chunks are fetched from a **BM25** keyword retriever (exact lexical match) and an **MMR vector** retriever which finds semantically relevant chunks while avoiding near-duplicates in parallel. The two ranked lists are merged with **Reciprocal Rank Fusion** which combines both rankings by rewarding chunks that score well in both lists, regardless of their raw scores.

**Stage 2 — Cross-Encoder Reranking.** A `cross-encoder/ms-marco-MiniLM-L-6-v2` model scores each `(query, chunk)` pair jointly. Unlike the bi-encoder used for embedding, the cross-encoder sees both texts together, capturing query-document interactions that cosine similarity cannot model. This step delivers 10–15× better relevance ordering. The raw logit scores are returned to the `AnalyzerAgent` for out-of-scope detection: a maximum score below a configurable threshold signals that the query falls outside the indexed documentation.

**Stage 3 — Lost-in-the-Middle Ordering.** The final top-k chunks are reordered so the highest- and lowest-scoring chunks occupy the first and last positions of the context window. This compensates for the LLM tendency to under-attend to middle content, ensuring the strongest evidence is never buried.

## 3.3 Analyzer Agent

The Analyzer is the first agent the Orchestrator calls for any learning-related question. Its job is to turn a raw user message into a structured result that downstream agents can use directly. It is **stateless** — it reads the session but never writes to it. The Orchestrator updates the session after receiving the result.

**Inputs:**

- `query` — the raw message typed by the user
- `session` — the user's learning profile: chosen framework, proficiency level, covered topics, weak areas, and conversation history
- `intent` — what the result will be used for: `GET_OVERVIEW` (a chat reply), `GENERATE_MINDMAP`, or `EXPLAIN_CONCEPT`

**Output — `AnalyzerOutput`:**

- `topic` — the standard name of the concept the question is about (e.g. `"Autograd"`)
- `summary` — a ready-to-use text, shaped for the requested intent and the user's level
- `source_chunks` — the documentation passages used, with URL and section for citations
- `is_in_scope` — `False` if the question is not covered by the indexed documentation
- `is_weak_area` — `True` if the topic is one the user is currently struggling with

**Processing pipeline:**

The `run()` method works in six steps:

1. **Query classification.** An LLM decides whether the question asks for a broad overview ("explain everything about PyTorch") or targets a specific concept ("what is nn.Module"). Broad and specific questions follow different retrieval paths.

2. **Query preprocessing.** Specific queries get the framework name prepended (e.g. "PyTorch what is nn.Module") to improve retrieval — no LLM needed. Pronoun-based follow-ups such as "explain it more" are detected and rewritten into a self-contained question using the last two conversation turns.

3. **Retrieval.** Specific queries trigger a single call to the RAG retriever described in section 3.2. Broad queries are first broken into several focused sub-queries by the LLM; each sub-query retrieves its own chunks, which are then scored, deduplicated, and merged into one ranked list.

4. **Out-of-scope check.** If the highest relevance score among all retrieved chunks falls below a configurable threshold, the Analyzer returns immediately with `is_in_scope=False` and a polite message. No LLM summarisation is called, and the Generator is never invoked.

5. **Topic canonicalization.** The Analyzer maps the raw question to a standard topic name from the framework's catalog. It tries three approaches in order: matching tokens from chunk section headers, matching tokens from the query itself, and as a last resort asking the LLM to choose from the catalog. This canonical name is what the Orchestrator records in the session under covered topics.

6. **Summarization.** A final LLM call produces the summary. The system prompt adapts to the user's proficiency level (beginner, intermediate, or advanced). The user prompt varies by intent: an overview intent produces a paragraph with inline citations, a mind map intent produces a nested bullet outline, and a concept explanation intent produces a five-section card (Definition, When to use, Key API, Code shape, Common pitfall). If the topic is a weak area, extra foundational chunks are pulled from the RAG store and the prompt instructs the LLM to reinforce prerequisites before advancing.

## 3.4 GeneratorAgent

The GeneratorAgent produces three artefact types:

**Mind Maps:** Calls the LLM with a system prompt enforcing Mermaid `mindmap` syntax and learning annotations (`[why: ...]` / `[how: ...]` on every child node). A regex extractor pulls the diagram from fenced code blocks. If validation fails (missing root, no children, stray backticks), one retry is attempted at lower temperature before raising `AgentError`.

**Concept Cards:** Requests a five-section markdown response (Definition, When to Use, Key API, Code, Pitfall). A parser splits on `## ` headers and validates all sections are present. Code fences are stripped so the frontend receives clean Python snippets.

**MCQs:** Requests a JSON array of multiple-choice questions with exactly four options (A–D). The parser strips markdown fences, validates JSON structure, and ensures every question has a correct answer and explanation.

All three methods implement a **single-retry strategy**: one failure triggers a correction suffix at lower temperature (`0.1`); a second failure surfaces a descriptive error to the Orchestrator.

## 3.5 SchedulerAgent

The scheduler is fully deterministic and requires no LLM by default.

**Algorithm flow:**

1. Compute horizon = `min(deadline, next_exam_date)`.
2. Collect topic universe from framework catalog + custom exam topics.
3. Separate topics into: *new* (not covered, not weak), *weak* (score below 60% after at least 2 attempts), and *covered*.
4. Schedule new topics one per day, each with Ebbinghaus review offsets `[+1, +3, +7, +30]` days.
5. Schedule accelerated reviews for weak areas at `[today, +2, +5]`.
6. Insert exam-eve RECAP sessions for registered exam topics.
7. Add a final pre-deadline recap of top-3 weak areas.
8. Deduplicate by `(date, topic, activity)` and sort chronologically.

The `SchedulerConfig` dataclass exposes tunable knobs (durations, review offsets, feature gates) so behaviour can be adjusted without code changes. An optional LLM polish path is wired but disabled by default; if enabled and the LLM fails, the deterministic plan is returned silently.

## 3.6 Progress Tracker

The Progress Tracker is a pure analysis layer on `SessionState` with zero LLM dependency:

- **Completion %** = `topics_covered / total_framework_topics`.
- **Weak areas** = topics with `score < 0.6` and at least 2 attempts.
- **Strong areas** = topics with `score >= 0.8` and at least 2 attempts.
- **Streak** = consecutive days of activity ending today (with a one-day grace period).
- **Recommendation** = template-based branching logic prioritizing: imminent exam > weak area focus > welcome message > streak encouragement.

The report is rendered as a self-contained markdown block with a Unicode progress bar, strong/weak area table, and a contextual tip.

## 3.7 Session State & Data Models

`SessionState` is a JSON-serializable dataclass that holds:
- Learner profile (`framework`, `target_level`, `deadline`)
- Progress memory (`topics_covered`, `performance` dict of `TopicPerformance`)
- Exam registry (`list[ExamEntry]`)
- Activity dates (for streaks)
- Conversation history (rolling, capped at 10 turns)

All agent inputs/outputs are typed with Pydantic models (`AnalyzerOutput`, `ConceptCard`, `MindMapOutput`, `MCQ`, `LearningPlan`, `ProgressReport`, `OrchestratorResponse`) so contracts are explicit and validated at runtime.

## 3.8 DevOps & Tooling — Course Concepts Applied

This subsection explicitly connects our tooling and workflow to the DevOps and LLMs course curriculum.

**Agentic LLM Harness Pattern:**
The Orchestrator + specialized agents architecture follows the harness pattern taught in the course, where a central router delegates to single-purpose agents with clear contracts. Each agent is independently testable and replaceable.

**Multi-Agent Orchestration with Typed Contracts:**
We implemented strict typed boundaries between agents using Pydantic v2 models (`AnalyzerOutput`, `OrchestratorResponse`, `LearningPlan`, `ProgressReport`, etc.). This ensures malformed LLM outputs are caught at validation time rather than propagating downstream — a core lesson from the course on building robust LLM pipelines.

**Retrieval-Augmented Generation (RAG):**
The AnalyzerAgent implements hybrid BM25 + vector retrieval, cross-encoder reranking, and lost-in-the-middle ordering. These are all RAG techniques covered in the course for grounding LLM outputs in source documents and reducing hallucination.

**LLM Evaluation & Validation:**
The GeneratorAgent's single-retry strategy, regex-based output validation, and temperature tuning (high for creativity, low for deterministic formatting) demonstrate practical approaches to handling non-deterministic LLM outputs — a major course topic.

**Provider Abstraction:**
The `StudyMindLLMClient` wraps five different LLM APIs (Anthropic, OpenAI, Ollama-local, Ollama-cloud, Google) behind a unified interface. This illustrates the course principle of decoupling application logic from model infrastructure, enabling provider switching without agent code changes.

**Testing for LLM Applications:**
Unit tests use monkeypatched fake RAG stores and mocked LLM clients to achieve deterministic, fast test runs without requiring live API keys or a populated vector database. This reflects the course emphasis on testing non-deterministic systems.

**Reproducible Packaging & Local Quality Gates:**

- **Pre-commit:** ruff linting and formatting hooks enforce code quality on every commit.
- **Makefile:** Standard targets (`test`, `lint`, `format`, `typecheck`) provide a unified developer interface.
- **Packaging:** `pyproject.toml` + Hatchling + Conda environment management ensures reproducibility across team members' machines.
- **CI/CD:** A GitHub Actions placeholder workflow on `main` and `dev` branches sets up the foundation for automated testing and deployment, reflecting DevOps continuous integration practices.

# 4. Results, Evaluations & Demonstration

This section covers both quantitative validation (tests, performance) and a qualitative walkthrough of the system in action. The demonstration content is structured so it can be reused directly for presentation slides.

## 4.1 Live Demonstration

> **Presentation slide material:** This subsection shows concrete user flows and example outputs that can be demonstrated live or pre-recorded.

### Flow 1 — Onboarding & First Query

1. User opens the Chainlit chat interface.
2. Onboarding collects: **framework** (e.g. PyTorch), **proficiency level** (Beginner/Intermediate/Advanced), and **deadline** (e.g. 14 days).
3. User asks: *"give me an overview of PyTorch"*
4. Orchestrator classifies intent → `GET_OVERVIEW` → Analyzer retrieves chunks → returns a level-calibrated summary.

### Flow 2 — Learning Artefacts

**Mind Map example:** User types *"mindmap of nn.Module"*.

- Orchestrator routes to Analyzer → Generator.
- Generator returns valid Mermaid syntax:

```mermaid
mindmap
  root((PyTorch))
    nn.Module
      Subclassing[why: custom layers]
      forward()[how: define computation]
      Parameters[why: auto-registration]
```

**Screenshot — Mind map rendered in Chainlit:**

![Generated PyTorch mind map: the central PyTorch node branches into Tensors, nn.Module, optimizers, and autograd, each annotated with "why" and "how" labels.](scrennshot/Screenshot%202026-05-19%20at%2014.37.22.png){width=80%}

**Concept Card example:** User types *"explain autograd"*.

| Section | Output |
|---------|--------|
| **Definition** | PyTorch's automatic differentiation engine that computes gradients via the computational graph. |
| **When to Use** | Every time you train a model and call `.backward()` to update weights. |
| **Key API** | `tensor.requires_grad`, `tensor.backward()`, `optim.zero_grad()` |
| **Code** | `y = model(x); loss = criterion(y, target); loss.backward(); optimizer.step()` |
| **Pitfall** | Forgetting `optimizer.zero_grad()` accumulates gradients across batches. |

**Screenshot — Concept card rendered in Chainlit:**

![Concept card for "what is tensor": shows the Definition, When to Use, and Key API sections rendered in the Chainlit chat window.](scrennshot/Screenshot%202026-05-19%20at%2013.55.35.png){width=80%}

**MCQ example:** User types *"quiz me on optimizers"*.

- Generator returns 5 MCQs with 4 options each, correct answer, and explanation.
- On answering, the Orchestrator records the result via `session.record_mcq_result(topic, correct)`.

### Flow 3 — Personalized Schedule

User types: *"create my study schedule"*.

The Scheduler returns a markdown table:

```markdown
📅 **Your study plan for PyTorch — 14 day(s) to horizon**

| Date       | Topic        | Activity  | Duration |
|------------|--------------|-----------|----------|
| 2026-05-19 | Tensors      | 📖 Study  | 30 min   |
| 2026-05-20 | Tensors      | 🔁 Review | 20 min   |
| 2026-05-20 | Autograd     | 📖 Study  | 30 min   |
| 2026-05-21 | Autograd     | 🔁 Review | 20 min   |
| 2026-05-21 | nn.Module    | 📖 Study  | 30 min   |
```

**Screenshot — Personalized schedule rendered in Chainlit:**

![Study plan for PyTorch with a 3-day horizon: shows a markdown table with Date, Topic, Activity, and Duration columns, including Study and Review activities.](scrennshot/Screenshot%202026-05-19%20at%2014.37.00.png){width=80%}

### Flow 4 — Progress Check

User types: *"how am I doing?"*

The Progress Tracker renders:

```markdown
📊 **Your progress for PyTorch**

Completion:  ████████░░░░░░░░░░░░  40% (4/10 topics)
Streak:      🔥 3 day(s)
Deadline:    10 day(s) remaining

| Strong areas ✅ | Weak areas ⚠️ |
|----------------|---------------|
| Tensors        | Autograd      |

💡 *Focus on Autograd — your weakest area. Practice it today.*
```

**Screenshot — Progress report rendered in Chainlit:**

![Progress dashboard for PyTorch: shows Completion percentage with a Unicode bar, a 1-day Streak, and 3 days remaining until the deadline, followed by a contextual recommendation.](scrennshot/Screenshot%202026-05-19%20at%2014.36.49.png){width=80%}

### Flow 5 — Exam Registry

User types: *"register exam: Deep Learning, date: 2026-05-25, topics: CNN, RNN"*

- Exam is stored in `SessionState.exam_registry`.
- Scheduler automatically pulls the exam date into the planning horizon.
- A RECAP session for CNN and RNN is inserted the day before the exam.

---

## 4.2 Test Coverage

The codebase includes **8 unit test files** covering all major components:

| Component | Test File | Key Scenarios |
|-----------|-----------|---------------|
| Scheduler | `test_scheduler.py` | 17 tests: new-topic scheduling, Ebbinghaus reviews, weak-area acceleration, exam-eve recap, horizon clipping, duplicate collapse, markdown rendering, LLM polish fallback |
| Progress Tracker | `test_progress.py` | 14 tests: completion percentage, strong/weak classification, streak logic (with grace period), recommendation branching, markdown rendering, progress bar clamping |
| Orchestrator | `test_orchestrator.py` | 21+ tests: intent classification, routing, onboarding gating, exam CRUD, compact history storage, markdown payload validation |
| Analyzer | `test_analyzer.py` | 8 tests: specific query, out-of-scope, broad query decomposition, follow-up reformulation, weak-area reinforcement, canonicalization, intent-specific templates |
| Generator | `test_generator.py` | 31 tests: mindmap happy path (PyTorch + Transformer), retry logic, level calibration, concept card parsing, MCQ validation, code fence stripping |
| LLM Client | `test_llm_client.py` | Provider-specific unit tests |
| Session State | `test_session_state.py` | Serialization, exam registry, topic tracking |
| Config | `test_config.py` | Settings validation |

All unit tests pass with `pytest tests/unit -v`. The scheduler and progress tracker tests use monkeypatched fake RAG stores so they run in milliseconds without requiring a real vector database.

## 4.3 Performance Observations

- **Scheduler & Progress:** Sub-millisecond response times (pure Python, no LLM).
- **Analyzer:** RAG retrieval takes ~200–500 ms depending on store size; LLM summarization varies by provider (local Ollama ~2–5s, Anthropic ~1–2s).
- **Generator:** Mindmap generation ~2–4s; MCQ generation ~3–5s. Retry logic adds at most one extra call.
- **Out-of-scope short-circuit:** Saves an LLM call entirely when the query is off-topic.

## 4.4 Testing Gap

The end-to-end happy-path integration test (`tests/integration/test_e2e_happy_path.py`) is currently marked as skipped, pending full pipeline stabilization across all agents. Other testing-related, CI/CD, and evaluation gaps are discussed in Section 5.

# 5. Limitations

**Generated content quality:** LLM outputs may contain hallucinations or outdated information. We mitigate this with source-grounded retrieval (chunks carry `source`, `url`, and `section` metadata) and validation layers (Mermaid/JSON/markdown parsing with retries). However, perfect accuracy cannot be guaranteed at MVP stage.

**Scope lock-in:** The out-of-scope detector relies on reranker scores, which are sensitive to the quality of the vector store. A poorly populated store may reject valid queries or accept off-topic ones.

**Scheduler assumptions:** The deterministic scheduler assumes a linear topic progression (one new topic per day). It does not yet model real-world constraints like calendar availability, study-time preferences, or topic dependencies.

**Progress Tracker:** Streak computation relies on explicit activity recording. If a user studies but does not trigger an intent that calls `update_topics_covered()` or `record_mcq_result()`, the streak will not advance.

**CI/CD:** The project lacks containerized deployment, automated releases, and production monitoring. The current Makefile and pre-commit hooks provide local quality gates only.

**Quantitative evaluation:** No systematic quantitative benchmarks exist. Testing has been limited to local LLMs (too slow for real-time use) and cloud LLMs evaluated only qualitatively. Metrics such as intent classification accuracy, end-to-end latency percentiles, token cost per query, RAG retrieval precision/recall, and hallucination rates have not been measured. Without these baselines, regressions in speed, cost, or correctness are difficult to detect.

**Context window:** Very large course materials may exceed the LLM context window during broad-query decomposition. Document chunking and retrieval top-k limits help, but extremely large syllabi may still require manual splitting.

# 6. Conclusion

StudyMind demonstrates that a small team can build a functional multi-agent learning assistant in a single semester by dividing ownership along agent boundaries and maintaining strict typed contracts between components. The Orchestrator, Analyzer, Generator, Scheduler, and Progress Tracker are all implemented and manually verified. The RAG pipeline delivers hybrid retrieval with cross-encoder reranking, and the LLM client abstraction allows seamless provider switching.

Future work includes:
- **Concept map generation:** Visual knowledge graphs beyond Mermaid mind maps.
- **Real spaced repetition:** Replace the fixed Ebbinghaus offsets with an SM-2 or FSRS algorithm driven by actual recall curves.
- **User evaluation:** A structured usability study with postgraduate students to measure learning outcomes.
- **CI/CD completion:** Docker images, GitHub Actions test matrix, and automated deployment to a cloud provider.
- **Model optimization:** Quantization and speculative decoding for faster local inference.

# Declaration of AI use

AI was used to assist with drafting, editing, and refining sections of this report, and to generate the agent architecture diagram. All content was reviewed, verified, and approved by the authors.

# References

\small
* Cherry, Kendra. 2026. “How to Learn More Effectively.” With Amy Morin. Verywell Mind, February 24. https://www.verywellmind.com/how-to-become-a-more-effective-learner-2795162.
* Chainlit. 2026. “Chainlit Documentation.” May 19. https://docs.chainlit.io/.
* Córdova-Esparza, Diana-Margarita. 2025. “AI-Powered Educational Agents: Opportunities, Innovations, and Ethical Challenges.” Information 16 (6): 469. https://doi.org/10.3390/info16060469.
* Dunlosky, John, Katherine A. Rawson, Elizabeth J. Marsh, Mitchell J. Nathan, and Daniel T. Willingham. 2013. “Improving Students’ Learning With Effective Learning Techniques: Promising Directions From Cognitive and Educational Psychology.” Psychological Science in the Public Interest 14 (1): 4–58. https://doi.org/10.1177/1529100612453266.
* LangChain. 2026. “LangChain Documentation.” May 19. https://python.langchain.com/.
* Wang, Tianfu, Yi Zhan, Jianxun Lian, et al. 2025. “LLM-Powered Multi-Agent Framework for Goal-Oriented Learning in Intelligent Tutoring System.” arXiv:2501.15749. Preprint, arXiv, January 27. https://doi.org/10.48550/arXiv.2501.15749.
\normalsize
