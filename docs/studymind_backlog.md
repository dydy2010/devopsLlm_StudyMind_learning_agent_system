# StudyMind — Project Backlog
> Multi-Agent Learning Assistant | 22-day Sprint | Team of 4

---

## Project Overview

**StudyMind** is a multi-agent AI application that helps engineers learn a new technical framework (e.g., PyTorch, Kubernetes, Terraform) before a user-defined deadline. The system ingests framework documentation via RAG or web scraping, generates a structured learning roadmap with mind maps, and adaptively tracks progress to surface weak areas and schedule practice sessions.

**Team:** Robin (Girardin), Dongyuan (Gao), Andrin (Kohler), Semrawit (Haile)  
**Stack:** Python, Streamlit (or Chainlit), LangChain/multi-agent framework, RAG pipeline  
**Target Framework for MVP:** PyTorch

---

## Epic Structure

| Epic | Description |
|------|-------------|
| **EP-1** | Infrastructure & Project Setup |
| **EP-2** | Analyzer Agent (RAG + Doc Ingestion) |
| **EP-3** | Generator Agent (Mind Map + MCQ + Content) |
| **EP-4** | Orchestrator Agent |
| **EP-5** | Scheduler & Progress Tracker Agent |
| **EP-6** | Frontend (Streamlit / Chainlit) |
| **EP-7** | Integration & End-to-End Testing |

---

## EP-1 — Infrastructure & Project Setup

---

### SM-001 · Repository & Project Structure Setup

**Epic:** EP-1  
**Priority:** 🔴 Critical  
**Assignee:** Robin  
**Estimate:** 2h  
**Dependencies:** None

**Description:**
Set up the GitHub repository with a clean, modular Python package structure.
All agents should be importable as modules.
Include a `.env` example, `requirements.txt`, `environment.yaml` (for conda/mamba package manager) and a top-level `README.md` describing the project and how to run it.

**Acceptance Criteria:**

- [ ] Repository is accessible to all 4 team members
- [ ] Directory structure follows Python package conventions (e.g., `src/agents/`, `src/core/`, `notebooks/`, `data/`)
- [ ] `.env.example` includes all required API key placeholders (e.g., `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`)
- [ ] `requirements.txt`, `environment.yaml` or `pyproject.toml` is present and functional
- [ ] `README.md` explains the project goal, setup steps, and how to launch the app
- [ ] All team members have accepted the GitHub invitation and can push/pull

**Notes**

See slide 24 of the course PowerPoint for the suggested project structure. Prefer Python scripts over notebooks for agent logic; use notebooks only for exploration and demonstration.

Suggested repository structure by the lecturer.

```
<root>/
├── README.md
├── environment.yaml
├── <project_name>/
│ ├── frontend/
│ │ └── ...
│ ├── backend/
│ │ └── ...
│ └── common/
│ └── ...
└── CICD/
├── Docker/
│ └── ...
└── ...
```

---

### SM-002 · Jira Board Setup & Task Assignment

**Epic:** EP-1  
**Priority:** 🔴 Critical  
**Assignee:** Robin  
**Estimate:** 1h  
**Dependencies:** None

**Description:**
Create the Jira project workspace and populate it with the tasks from this backlog. Assign owners to each task and ensure all team members have access.

**Acceptance Criteria:**

- [ ] Jira project "StudyMind" is created and all members have access
- [ ] All tickets from this backlog are created in Jira
- [ ] Each ticket has an assignee, priority, and epic label
- [ ] Board is set up with columns: Backlog / In Progress / In Review / Done

---

### SM-003 · Shared Configuration & LLM Client Module

**Epic:** EP-1  
**Priority:** 🔴 Critical  
**Assignee:** Robin  
**Estimate:** 2h  
**Dependencies:** SM-001

**Description:**  
Create a shared `config.py` and a reusable LLM client wrapper so all agents use a consistent interface to call the LLM (Claude Sonnet or equivalent). This avoids code duplication across agents.

**Acceptance Criteria:**

- [ ] `config.py` loads all environment variables cleanly
- [ ] A `llm_client.py` module wraps the LLM API call with basic error handling
- [ ] All agents import from this shared module rather than initializing their own clients
- [ ] Tested with a simple "hello world" LLM call

---


## EP-2 — Analyzer Agent (RAG + Doc Ingestion)

---

### SM-010 · Research & Decide Documentation Ingestion Strategy

**Epic:** EP-2  
**Priority:** 🔴 Critical  
**Assignee:** Andrin  
**Estimate:** 3h  
**Dependencies:** SM-001

**Description:**  

Investigate and decide how PyTorch documentation will be ingested and under which form.
Three candidate approaches for downloading: (1) download the official PyTorch PDF/HTML/EPUB build, (2) use a scraping library (e.g., `crawl4ai`, `scrapy`, `BeautifulSoup`) to mirror the docs site, (3) manually export key pages to Markdown files.
Two candidate approaches for storage: (1) a vector database, (2) a graph network.
With respect to storage, the second approach inherent capabilities of representing relationshiops would work better with the `Generator` Agent.
As such, it is worth looking at frameworks such as `LlamaIndex` or `LangChain - LLMGraphTransformer` that enable efficient & automatized graph network creation.

Choose the approach that balances reliability and implementation effort given the 22-day timeline.

**Acceptance Criteria:**

- [ ] A brief written decision note (in the repo or Jira comment) documenting the chosen approach and rationale
- [ ] The decision should pertain both the way of downloading and storing.
- [ ] PyTorch documentation is successfully downloaded (PDF, Markdown or HTML) and stored in a usable format.
- [ ] At minimum, the following sections are covered: core modules (`nn.Module`, `Tensor`, `DataLoader`, `optim`), quickstart guide, and API reference for top-level classes

**Notes:**  
Robin found that PyTorch, NumPy, and Django ship with pre-built PDF/EPUB/HTML documentation builds.
PyTorch for example can be build by using the source github repository: Intruction in [PyTorch - README.md - Section: Building a PDF](https://github.com/pytorch/pytorch#building-a-pdf)
Check `pydoc` as well. Dongyuan suggested a fallback: manually copy-paste key sections into Markdown files if automation proves unreliable.

---

### SM-011 · Document Storage 

**Epic:** EP-2  
**Priority:** 🔴 Critical
**Assignee:** Andrin  
**Estimate:** 4h  
**Dependencies:** SM-010, SM-003

**Description:**  
Build the pipeline that takes the raw ingested documentation (PDF, HTML, or Markdown) and transforms it

(1) into embedded vector chunks stored in a local vector store (e.g., FAISS or ChromaDB) or
(2) into a usable graph network (e.g. NetworkX)

This is the foundation of the RAG system.

**Acceptance Criteria:**

Note acceptance criterias varies depending on the approach chosen.

- [ ] (1) Documents are chunked with appropriate chunk size and overlap (e.g., 512 tokens, 50 token overlap)
- [ ] (1) Chunks are embedded using a consistent embedding model (e.g., `text-embedding-3-small` or equivalent)
- [ ] (1) Embeddings are persisted to disk so they don't need to be regenerated on each run.
- [ ] (2) Documents are transformed into a network that precise both archictural relatitionship`(torch.nn.Linear, inherits_from, torch.nn.Module)`, procedural knowledge (e.g. How is `torch.nn.Module` used? What his parameters?) and conceptual knowledge (e.g. why is `torch.nn.Module` important, what does it do?)
- [ ] (2) The network is persisted to disk so that it doesn't need to be regenerated on each run.
- [ ] A utility function `retrieve(query: str, top_k: int) -> list[str]` is available for other agents to use
- [ ] Basic test: querying "What is nn.Module?" returns relevant PyTorch documentation chunks

---

### SM-012 · Analyzer Agent — Contextual Retrieval & Summarization

**Epic:** EP-2  
**Priority:** 🔴 Critical  
**Assignee:** Andrin  
**Estimate:** 4h  
**Dependencies:** SM-011

**Description:**  
Implement the Analyzer Agent as a Python module. Given a user query or topic (e.g., "explain PyTorch optimizers"), it retrieves the most relevant documents and returns a structured summary for downstream agents (Generator, Orchestrator).

**Acceptance Criteria:**
- [ ] `AnalyzerAgent` class or function accepts a query string and returns structured context (topic summary + raw chunks)
- [ ] Output format is consistent and documented (e.g., a `dict` or `dataclass` with `topic`, `summary`, `source_chunks`)
- [ ] Agent handles gracefully the case where no relevant chunks are found
- [ ] Tested with at least 3 distinct queries covering conceptual and procedural knowledge
- [ ] Module is importable from `src/agents/analyzer.py`

---

## EP-3 — Generator Agent (Mind Map + MCQ + Content)

---

### SM-020 · Generator Agent — Mermaid Mind Map Generation

**Epic:** EP-3  
**Priority:** 🔴 Critical  
**Assignee:** Semrawit  
**Estimate:** 4h  
**Dependencies:** SM-012

**Description:**
Build the component of the Generator Agent that produces a Mermaid.js diagram from the Analyzer's structured output.
The mind map should visually represent the architecture of the framework or the relationships between the concepts the user is learning.

Optimizing learning, the mind map should focus in answering 2 critical questions for its components:

- Why are component X important ?
- How does X and Y relates to each other

**Acceptance Criteria:**
- [ ] Given an `AnalyzerAgent` output, the generator produces a valid Mermaid diagram string
- [ ] The diagram correctly represents at nodes with labeled relationships of importance or relatedness (e.g., `nn.Module` → `nn.Linear`, `nn.Conv2d`)
- [ ] The Mermaid string renders correctly in GitHub Markdown or HTML preview or a Mermaid live editor
- [ ] Output is returned as a string and can be displayed in the Streamlit / Chainlit frontend
- [ ] Tested with at least 2 different query.

**Notes:**  
Mermaid diagrams are supported natively in GitHub and can be rendered in Streamlit using `st.markdown()` or a custom component. This is the primary "overview" tool before the user enters practice mode.

---

### SM-022 · Generator Agent — Concept Summary Card Generation

**Epic:** EP-3  
**Priority:** 🟠 High  
**Assignee:** Semrawit  
**Estimate:** 2h  
**Dependencies:** SM-012

**Description:**  
Build the concept summary card component. For a given module or concept (e.g., `DataLoader`), produce a short structured card: what it is, why it matters, how to use it (with a minimal code snippet), and how it relates to other components.

**Acceptance Criteria:**
- [ ] Summary card contains: concept name, 2–3 sentence description, a concise code example, and a list of related components
- [ ] Output is structured (e.g., a `dict` or `dataclass`) and renderable as Markdown
- [ ] Cards are grounded in the retrieved documentation (no hallucinated API details)
- [ ] Tested with at least 3 PyTorch components

---

## EP-4 — Orchestrator Agent

---

### SM-030 · Orchestrator Agent — Core Routing Logic

**Epic:** EP-4  
**Priority:** 🔴 Critical  
**Assignee:** Dongyuan  
**Estimate:** 5h  
**Dependencies:** SM-012, SM-020, SM-021

**Description:**  
Build the Orchestrator Agent, which is the main interface between the user and all sub-agents. It interprets user intent from the chat, decides which agent(s) to call, passes the appropriate context, and returns the result to the user.

**Acceptance Criteria:**
- [ ] Orchestrator can classify user intent into at least the following categories: `generate_mindmap`, `generate_summary_card`, `check_progress`, `schedule_session`
- [ ] For each intent, it calls the correct downstream agent(s) with the right parameters
- [ ] Multi-step flows are handled (e.g., `get_summary_card` → `generate_mindmap` in sequence)
- [ ] Returns a coherent, user-facing response in natural language, including any structured outputs (mind maps, MCQs) from sub-agents
- [ ] Gracefully handles unrecognized intents with a helpful clarification message
- [ ] Module is importable from `src/agents/orchestrator.py`

---

### SM-031 · Orchestrator Agent — Session State Management

**Epic:** EP-4  
**Priority:** 🟠 High  
**Assignee:** Dongyuan  
**Estimate:** 3h  
**Dependencies:** SM-030

**Description:**  
The Orchestrator must maintain a lightweight session state across a conversation: current framework being learned, user's target level, deadline, topics covered so far, and performance on exercises.

**Acceptance Criteria:**
- [ ] Session state is initialized when user selects framework + deadline + target level
- [ ] State is updated after each agent interaction (e.g., MCQ session completed, topic marked as weak)
- [ ] State is accessible by all agents during a session (passed as context or via a shared state object)
- [ ] State is serializable (e.g., JSON) so it can be persisted to disk between sessions
- [ ] Tested by simulating a 3-step user interaction flow

---

## EP-5 — Scheduler & Progress Tracker Agent

**Epic:** EP-5  
**Priority:** 🟠 High  
**Assignee:** Dongyuan  
**Estimate:** 3h  
**Dependencies:** SM-040, SM-031

**Description:**  
Build the Scheduler Agent that generates a structured learning plan based on: the user's deadline, target level, the topics covered by the framework, and detected weak areas. The plan should recommend which topics to study next and in what order.

**Acceptance Criteria:**
- [ ] Given a deadline and a list of framework topics, produces a day-by-day or session-by-session learning plan
- [ ] Weak or hard areas are prioritized and scheduled for re-practice (spaced repetition logic, even if simplified)
- [ ] Plan output is structured (e.g., `list[dict]` with `date`, `topic`, `activity_type`, `estimated_duration_min`)
- [ ] Plan is rendered in the frontend as a readable schedule
- [ ] Tested with a 7-day and 14-day deadline scenario

---

## EP-6 — Frontend (Streamlit / Chainlit)

---

### SM-050 · Frontend Scaffold — Chat Interface

**Epic:** EP-6  
**Priority:** 🔴 Critical  
**Assignee:** Robin  
**Estimate:** 3h  
**Dependencies:** SM-001, SM-030

**Description:**  
Set up the Streamlit (or Chainlit) application with a basic chat interface.
The user should be able to type messages, receive responses from the Orchestrator,
and see structured outputs (mind maps, summaries) rendered inline.

**Acceptance Criteria:**
- [ ] App launches with `streamlit run app.py` (or `chainlit run app.py`)
- [ ] Chat interface displays conversation history with user and assistant turns clearly differentiated
- [ ] Mermaid diagrams render inline in the chat (via `st.markdown()` or equivalent)
- [ ] Concepts summary clearly highlights the key points of why a particular aspect is important and how does it relate to other concepts.
- [ ] App is runnable locally by any team member after `pip install -r requirements.txt`

**Notes:**  
Chainlit was flagged by Robin as a strong alternative to Streamlit for conversational agents — it handles async and multi-turn conversations more naturally.
Evaluate quickly; default to Streamlit if Chainlit adds setup friction.

---

### SM-051 · Frontend — Framework Onboarding Flow

**Epic:** EP-6  
**Priority:** 🟠 High  
**Assignee:** Robin  
**Estimate:** 2h  
**Dependencies:** SM-050, SM-030

**Description:**  
Build the initial onboarding UI where the user selects their framework, sets a deadline, and chooses their target level (beginner / intermediate / advanced). This data initializes the session state.

**Acceptance Criteria:**
- [ ] User can select a framework from a dropdown (at minimum: "PyTorch")
- [ ] User can set a target date using a date picker
- [ ] User can select a target proficiency level
- [ ] On submission, the session state is initialized and the Orchestrator is called to generate the initial learning roadmap
- [ ] Onboarding state is not shown again once the session has started

---

### SM-052 · Frontend — Schedule Dashboard (Optional)

**Epic:** EP-6  
**Priority:** 🟡 Medium  
**Assignee:** Robin  
**Estimate:** 2h  
**Dependencies:** SM-040, SM-041, SM-050

**Description:**  
Add a secondary tab or sidebar panel in Streamlit showing the user's current learning plan, topics covered, and upcoming scheduled sessions.

**Acceptance Criteria:**
- [ ] Dashboard is accessible via a sidebar toggle or secondary tab
- [ ] Displays: topics completed (✓), topics in progress,and next scheduled session
- [ ] Data is read from the session state — no separate data store required for MVP
- [ ] Updates in real-time after each practice session

---

## EP-7 — Integration & End-to-End Testing

---

### SM-060 · End-to-End Integration Test — Happy Path

**Epic:** EP-7  
**Priority:** 🔴 Critical  
**Assignee:** All  
**Estimate:** 3h  
**Dependencies:** SM-012, SM-022, SM-030, SM-040, SM-050

**Description:**  
Validate the full core user flow from end to end: user selects PyTorch + deadline + level → system generates mind map → user completes MCQ session → system updates progress → system recommends next topic.

**Acceptance Criteria:**
- [ ] Full flow completes without errors in the Streamlit UI
- [ ] Mind map is generated and displayed correctly
- [ ] Summary is generated and displayed correctly
- [ ] Next session recommendation is shown to the user
- [ ] A brief walkthrough recording or screenshot set is saved in `/docs/demo/`

---

### SM-061 · Bug Fix & Polish Sprint

**Epic:** EP-7  
**Priority:** 🟠 High  
**Assignee:** All  
**Estimate:** 4h  
**Dependencies:** SM-060

**Description:**  
Dedicated time block in the final 2–3 days for fixing bugs surfaced during integration testing, improving prompt quality, and polishing the UI for the demo/submission.

**Acceptance Criteria:**
- [ ] No critical bugs (app crashes, empty responses, broken renders) in the demo flow
- [ ] LLM prompt templates reviewed and refined for all agents
- [ ] `README.md` is up to date with final setup and run instructions
- [ ] Codebase is cleaned up (no dead code, secrets committed, or broken imports)

---

## Task Summary & Ownership

| Ticket | Title | Owner | Priority | Estimate |
|--------|-------|-------|----------|----------|
| SM-001 | Repo & Project Structure | Robin | 🔴 Critical | 2h |
| SM-002 | Jira Board Setup | Robin | 🔴 Critical | 1h |
| SM-003 | Shared Config & LLM Client | Robin | 🔴 Critical | 2h |
| SM-010 | Doc Ingestion Strategy | Andrin | 🔴 Critical | 3h |
| SM-011 | Chunking & Embedding Pipeline | Andrin | 🔴 Critical | 4h |
| SM-012 | Analyzer Agent | Andrin | 🔴 Critical | 4h |
| SM-020 | Generator — Mind Map | Semrawit | 🔴 Critical | 4h |
| SM-022 | Generator — Summary Cards | Semrawit | 🟠 High | 2h |
| SM-030 | Orchestrator — Routing Logic | Dongyuan | 🔴 Critical | 5h |
| SM-031 | Orchestrator — Session State | Dongyuan | 🟠 High | 3h |
| SM-041 | Scheduler — Learning Plan | Dongyuan | 🟠 High | 3h |
| SM-050 | Frontend — Chat Interface | Robin | 🔴 Critical | 3h |
| SM-051 | Frontend — Onboarding Flow | Robin | 🟠 High | 2h |
| SM-052 | Frontend — Progress Dashboard | Robin | 🟡 Medium | 2h |
| SM-060 | E2E Integration Test | All | 🔴 Critical | 3h |
| SM-061 | Bug Fix & Polish | All | 🟠 High | 4h |

**Total estimated effort: ~57h** (~14h per person over 22 days — feasible given part-time availability)

---

## Dependency Graph

```
SM-001 (Repo Setup)
  └─ SM-003 (LLM Client)
       └─ SM-010 (Doc Ingestion)
            └─ SM-011 (Chunking & RAG)
                 └─ SM-012 (Analyzer Agent)
                      ├─ SM-020 (Mindmap Generator)
                      ├─ SM-022 (Summary Cards)
                      └─ SM-030 (Orchestrator Routing)
                           ├─ SM-031 (Session State)
                           │    ├─ SM-040 (Progress Tracker)
                           │    │    └─ SM-041 (Scheduler)
                           │    └─ SM-052 (Dashboard)
                           └─ SM-050 (Chat Interface)
                                └─ SM-051 (Onboarding Flow)

SM-060 (E2E Test) ← depends on SM-012, SM-022, SM-030, SM-040, SM-050
SM-061 (Polish)   ← depends on SM-060
```

---

## Recommended 22-Day Sprint Plan

| Days | Focus |
|------|-------|
| **Days 1–3** | SM-001, SM-002, SM-003 — Repo, Jira, shared config |
| **Days 4–8** | SM-010, SM-011, SM-012 — Andrin builds the full Analyzer/RAG pipeline |
| **Days 4–8** | SM-050, SM-051 — Robin scaffolds frontend chat + onboarding |
| **Days 6–12** | SM-020, SM-022 — Semrawit builds the Generator Agent |
| **Days 6–14** | SM-030, SM-031, SM-040, SM-041 — Dongyuan builds Orchestrator + Scheduler |
| **Days 15–19** | SM-060 — Full integration, all agents wired together |
| **Days 20–22** | SM-061 — Bug fixes, prompt tuning, demo prep |
