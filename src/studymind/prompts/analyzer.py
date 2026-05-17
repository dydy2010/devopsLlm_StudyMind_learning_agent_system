"""
Prompts for Analyzer Agent — SM-012
Owner: Andrin Kohler

All prompt strings, level-conditioned guidance blocks, and the FOLLOWUP_PATTERN
regex used by the query-preprocessing stage live here. The Analyzer never
embeds prompt text inline; it only references the constants in this module.

Why so many templates: the Analyzer serves three distinct downstream consumers
(chat reply, mind-map generator, concept-card generator) and three learner
levels (beginner/intermediate/advanced). Combining intent-specific user
templates with level-conditioned system guidance keeps each prompt small and
focused while still producing nine effective behaviours from one code path.
"""

from __future__ import annotations

import re

from studymind.core.schemas import ProficiencyLevel

# ── Level-conditioned guidance ───────────────────────────────────────────────
# Injected into ANALYZER_SYSTEM via the {level_guidance} slot. The Analyzer
# looks up the right entry by session.target_level. Keeping these as a dict
# (rather than three separate string constants) lets the Analyzer pick the
# right one with a single subscript, and adding a new level (e.g. EXPERT) only
# requires adding one entry here — no changes to the run() pipeline.
LEVEL_GUIDANCE: dict[ProficiencyLevel, str] = {
    ProficiencyLevel.BEGINNER: (
        "Use plain language and at least one real-world analogy. "
        "Avoid API names unless they appear in the chunks. "
        "Prioritise the WHY over the HOW."
    ),
    ProficiencyLevel.INTERMEDIATE: (
        "Balance conceptual explanation with concrete API/class names from the chunks. "
        "Assume the learner knows Python and basic ML terminology."
    ),
    ProficiencyLevel.ADVANCED: (
        "Be technically precise. Reference exact class names, method signatures, "
        "and edge cases mentioned in the chunks. Skip motivational framing."
    ),
}

# ── Summarisation: system + intent-conditioned user templates ────────────────

ANALYZER_SYSTEM = """\
You are an expert technical educator summarising official framework documentation
for a learner. Stick to facts supported by the chunks below; if a chunk is empty
or off-topic, ignore it. Never fabricate API names, signatures, or behaviours
that are not in the chunks.

Cite your sources inline using square-bracket numbers ([1], [2], …) that match
the chunk indices in the user prompt. Every non-trivial factual claim should
carry a citation. Cite multiple chunks with [1][2] when several support the
same claim. Never invent or guess citation numbers — only cite indices that
actually appear in the chunks above.

{level_guidance}

{reinforcement_note}
"""

# Filled in when the topic is one of the learner's weak areas; otherwise blank.
REINFORCEMENT_NOTE = (
    "The learner is currently struggling with this topic. Emphasise foundational "
    "concepts, name the most common misconceptions explicitly, and revisit "
    "prerequisites before moving on."
)

# Common header used by every user template — single source of truth for the
# chunk/topic preamble so the three intent templates only differ in their tail.
_USER_HEADER = """\
Topic: {topic}

Documentation chunks:
{chunks}

{covered_topics_block}
"""

ANALYZER_USER_TEMPLATE_OVERVIEW = (
    _USER_HEADER
    + """
Write a 4-6 sentence paragraph summarising the topic. The first sentence must
define what it is; the rest should cover purpose, when to use it, and how it
relates to the framework's broader pipeline.

Cite the supporting chunk for every factual claim using square-bracket numbers
matching the chunk indices above (e.g. [1], [2], or [1][3] if multiple chunks
support the same claim). Place the citation immediately after the claim it
supports. Do not invent citation numbers — only use indices that appear above.
"""
)

ANALYZER_USER_TEMPLATE_MINDMAP = (
    _USER_HEADER
    + """
Produce a hierarchical bullet outline for a mind map:

- Root: {topic}
  - 3 to 5 child branches (key sub-concepts)
    - 1 or 2 leaf bullets per branch (concrete details or APIs)

Use Markdown nested bullets. No prose. No code fences. The Generator will
convert this tree directly into Mermaid `mindmap` syntax, so keep node text
short (max 6 words).
"""
)

ANALYZER_USER_TEMPLATE_CONCEPT_CARD = (
    _USER_HEADER
    + """
Produce a concept card with EXACTLY these five Markdown sections, in this order:

### Definition
One sentence. Cite the supporting chunk(s) with [n] where n matches the chunk
index above (e.g. [1] or [2][3]).

### When to use
1-2 sentences naming the situation it fits. Cite with [n] as in Definition.

### Key API
The principal class / function name from the chunks, with one-line signature.
Cite the chunk where the API appears with [n].

### Code shape
A minimal Python snippet (3-6 lines) inside a ```python fence. No citations
inside the code block.

### Common pitfall
One sentence naming a frequent mistake. Cite with [n] if the pitfall is named
in a chunk; otherwise omit the citation.

Only use citation indices that appear in the chunks above. Do not invent
citation numbers.
"""
)

# ── Broad-query decomposition ────────────────────────────────────────────────
# Triggered when _classify_query_breadth() returns True (e.g. for queries like
# "explain everything about PyTorch" or "give me an overview"). The Analyzer
# asks the LLM to emit settings.analyzer_subquery_count newline-separated
# sub-queries seeded with the framework's canonical topic list.

DECOMPOSE_SYSTEM = (
    "You break a broad learner question into focused, retrievable sub-queries. "
    "Each sub-query must target one specific topic from the supplied catalog "
    "and read like a query a developer would type into a documentation search box."
)

DECOMPOSE_USER_TEMPLATE = """\
Framework: {framework}
Broad question: {query}

Catalog of canonical topics for this framework (pick from these):
{catalog}

Produce exactly {n} sub-queries, one per line, no numbering, no bullets, no
extra commentary. Each sub-query should be a short noun phrase or question,
6-10 words long.
"""

# ── Follow-up reformulation ──────────────────────────────────────────────────
# Triggered when FOLLOWUP_PATTERN matches AND the query has no domain anchor
# (no token overlaps with the framework's topic catalog). Rewrites pronouns
# like "it" or "that" using the last two turns of conversation_history.

REFORMULATE_SYSTEM = (
    "You rewrite vague learner follow-up questions into self-contained queries "
    "by resolving pronouns against the previous turns of the conversation. "
    "Preserve the learner's intent; do not invent new facts."
)

REFORMULATE_USER_TEMPLATE = """\
Recent conversation (most recent last):
{history}

Follow-up question (rewrite this into a self-contained query):
{query}

Respond with the rewritten query only — no preamble, no quotes.
"""

# ── Topic canonicalisation (stage 3 LLM fallback) ────────────────────────────
# Reached only when token-subset matching against chunk breadcrumbs (stage 1)
# AND token-overlap matching against the catalog (stage 2) both fail. Hands
# the closed catalog to the LLM as a multiple-choice classifier.

CANONICALIZE_SYSTEM = (
    "You classify a learner's question into exactly one canonical topic name "
    "from a fixed catalog. Respond with the topic name exactly as written in "
    "the catalog — no quotes, no explanation, no extra characters."
)

CANONICALIZE_USER_TEMPLATE = """\
Query: {query}

Catalog (choose exactly one):
{catalog}

Topic:"""

# ── Out-of-scope user message ────────────────────────────────────────────────
# Used as AnalyzerOutput.summary when the max reranker score falls below
# settings.out_of_scope_score_threshold. Surfaced verbatim to the user by
# the Orchestrator; no LLM call involved.

OUT_OF_SCOPE_TEMPLATE = (
    "I couldn't find documentation about '{query}' in the indexed {framework} "
    "docs. Try rephrasing your question, or ask about a different topic that's "
    "covered by the framework."
)

# ── Broad-query classification (LLM-based) ──────────────────────────────────

CLASSIFY_SYSTEM = (
    "You are a classifier that determines whether a user query asks for a broad "
    "comprehensive overview or a focused specific answer about a single concept. "
    "Respond with only one word: 'broad' or 'specific'."
)

CLASSIFY_USER_TEMPLATE = (
    "Query: {query}\n\n"
    "Is this a broad query asking for comprehensive coverage/overview of multiple topics, "
    "or a specific query focused on a single concept? "
    "Respond with only: broad OR specific"
)

# Follow-up pronouns. A bare match is necessary but not sufficient — the
# analyzer additionally checks for absence of a domain anchor (no token
# overlap with the framework's topic catalog). "tell me more about tensors"
# has "more" but also "tensors", so it is NOT treated as a follow-up.
FOLLOWUP_PATTERN = re.compile(r"\b(it|this|that|more|deeper|again)\b", re.IGNORECASE)
