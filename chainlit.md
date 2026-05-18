# Welcome to StudyMind

**Your AI-powered framework learning companion — precise, adaptive, and built for deep work.**

StudyMind ingests official framework documentation into a local vector store and uses a
multi-agent pipeline (Analyzer → Generator → Scheduler) to help you master engineering
frameworks like PyTorch. Every answer is grounded in real docs with traceable citations.

---

## What StudyMind can do

| Capability | Description |
|---|---|
| **Overview** | Get a 4–6 sentence summary of any framework concept with inline citations `[1]`, `[2]`… |
| **Mind Map** | Generate a visual Mermaid mind map breaking down a topic into sub-concepts with `why`/`how` annotations |
| **Concept Card** | Produce a 5-section explainer: Definition, When to Use, Key API, Code Example, Common Pitfall |
| **MCQ Quiz** | Generate multiple-choice questions calibrated to your proficiency level (beginner/intermediate/advanced) |
| **Study Schedule** | Build a personalised study plan using the Ebbinghaus Forgetting Curve with spaced-repetition reviews |
| **Progress Tracker** | See your completion percentage, study streak, strong/weak areas, and a tailored recommendation |
| **Exam Registry** | Register upcoming exams with topics and dates — the scheduler prioritises them automatically |

---

## Getting started

1. **Open the app** — StudyMind runs as a Chainlit application.
2. **Complete onboarding** — you'll be prompted for:
   - 🧩 **Framework** you want to learn (e.g. `PyTorch`)
   - 📈 **Proficiency level** — `beginner`, `intermediate`, or `advanced`
   - 📅 **Deadline** in `YYYY-MM-DD` format
3. **Start asking** — type a query or use one of the starter prompts.

At any time you can change the LLM provider and model via the chat settings panel.

---

## Commands (keyword triggers)

StudyMind uses **keyword-based intent detection**. Type any of the following in your message
to trigger the corresponding pipeline. Only **one command per message** is supported — the
first matching keyword wins.

### Learning commands

| Keywords | Triggers | What you get |
|---|---|---|
| `overview`, `summary`, `big picture` | **Overview** | A concise paragraph with doc citations |
| `mindmap`, `mind map`, `mermaid` | **Mind Map** | A visual Mermaid mind map diagram |
| `explain`, `what is`, `how does` | **Concept Card** | A 5-section concept explainer |
| `mcq`, `quiz`, `practice question` | **MCQ Quiz** | Interactive multiple-choice questions |
| `schedule`, `plan`, `deadline`, `next session` | **Study Schedule** | A spaced-repetition study plan as a markdown table |
| `progress`, `weak area`, `how am i doing` | **Progress Report** | Completion bar, streak, strong/weak areas, recommendation |

## How the pipeline works

Every learning command goes through a multi-agent chain:

```text
Your message
    │
    ▼
Orchestrator — classifies intent via keywords
    │
    ▼
Analyzer — retrieves relevant docs from the vector store,
           canonicalises the topic, writes a level-calibrated summary
    │
    (if query is out-of-scope → friendly message, no further agents)
    │
    ▼
Generator — produces the artefact (mind map, concept card, or MCQs)
    │
    ▼
Frontend — renders the result as text, image, or interactive element
```

The **Scheduler** and **Progress Tracker** run directly from your session data without
invoking the Analyzer or Generator.

## Supported LLM providers

You can switch providers and models anytime in the chat settings:

| Provider | Requires |
|---|---|
| **Anthropic** (Claude) | `ANTHROPIC_API_KEY` in `.env` |
| **OpenAI** (GPT) | `OPENAI_API_KEY` in `.env` |
| **Google** (Gemini) | `GEMINI_API_KEY` in `.env` |
| **Ollama Cloud** | `OLLAMA_API_KEY` in `.env` |
| **Ollama Local** | Ollama running locally — no key needed |

---

## Known limitations

### One command at a time

The keyword-based classifier processes **one intent per message**. If your message contains
multiple triggers (e.g. "give me an overview and a mind map"), only the first matching
keyword is used. Send separate messages for each action.

### Keyword matching is simple

Intent detection is deterministic and keyword-based. Paraphrases that don't contain the
exact trigger words (e.g. "draw me a diagram" instead of "mind map") will fall through to
the generic chat handler rather than producing a structured artefact. Stick to the keywords
listed above for the best experience.

### No conversational context for intents

Unlike the Analyzer's follow-up detection (which uses conversation history), the Orchestrator's
intent classifier only looks at the **current message**. So "do that again" won't re-trigger
the previous action — it will be treated as an unknown intent.

### Concept card rendering

The concept card is generated via the Analyzer + Generator pipeline but the Chainlit
rendering path is still being polished. You may receive a markdown text version rather
than a formatted UI card.

### No streaming for artefacts

Mind maps, concept cards, and MCQs are generated server-side and rendered as complete
blocks — they do not stream token-by-token like the overview summaries do.

### RAG scope limited to ingested docs

Answers are only as good as the documentation that was crawled. The default vector store
covers PyTorch core modules. Queries about framework features not yet in the index will
return an out-of-scope message. Run `python -m studymind.rag.ingestion` to rebuild or
expand the index.

### Weak-area detection requires MCQ activity

The system detects weak areas only from MCQ results (attempts ≥ 2, score < 60%).
Topics studied via reading or mind maps alone won't trigger weak-area reinforcement
until you've practiced them with quizzes.

### No cross-session persistence (current deployment)

Session state (topics covered, exam registry, performance data) lives in memory for the
duration of the chat session. It is not yet persisted to disk between app restarts in the
Chainlit deployment. The `SessionState` class supports JSON serialisation — persistence
is wired in code but not yet activated in `on_chat_start`.

### LLM provider must be configured before chat

Switch your provider and model via the settings panel **before** sending messages.
Changing the provider mid-conversation creates a new LLM client but does not retroactively
update artefacts already generated.

### Exam CRUD pipelines (remove/list) are partially stubbed

Registering exams works end-to-end. Listing exams works. Removing exams by name works
(`remove exam: <subject>`). The Chainlit route handlers for `REMOVE_EXAM` and `LIST_EXAMS`
intents currently raise `NotImplementedError` in the frontend layer — these intents are
handled directly by the Orchestrator instead; the frontend route stubs are placeholders
for future enhanced UI.

### One framework at a time

StudyMind is designed for single-framework mastery. The onboarding process captures one
framework per session. To switch frameworks, start a new chat.
