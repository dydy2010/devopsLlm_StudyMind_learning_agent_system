"""
Analyzer Agent — SM-012
Owner: Andrin Kohler

First hop in every user turn after the Orchestrator classifies intent. The
Analyzer turns a raw user question into a structured `AnalyzerOutput` that the
Generator and Orchestrator consume.

End-to-end flow inside `run()`:

    user query + session + intent
        │
        ├── _classify_query_breadth()  ──► LLM: "broad" or "specific"?
        │
        ├── if not broad and _is_followup(): ──► REFORMULATE prompt   (Req 1c)
        │                                       (only if no domain anchor)
        │
        ├── if broad:        ──► DECOMPOSE prompt
        │                       → N sub-queries
        │                       → retrieve() per sub-query
        │                       → min-max normalise scores
        │                       → dedupe + merge            (Req 1b)
        │   else:
        │                       _reformulate() + retrieve() (Req 1a)
        │
        ├── max(score) < threshold? ──► out-of-scope short-circuit  (Req 2b)
        │                               (Pydantic AnalyzerOutput
        │                                with is_in_scope=False)
        │
        ├── _canonicalize_topic()                          (Req 5)
        │     (skipped for broad queries — topic = framework name)
        │     stage 1: token-subset against chunk sections
        │     stage 2: token-overlap against catalog
        │     stage 3: LLM fallback with closed catalog
        │
        ├── topic ∈ weak_areas? ──► extra retrieval         (Req 6)
        │                          → dedupe-merge into chunks
        │
        └── _summarise()                                    (Req 3)
              intent-specific user template +
              level-conditioned system prompt +
              optional reinforcement note
              → AnalyzerOutput

The Analyzer is deliberately a pure function: it reads `SessionState` but does
NOT mutate it. The Orchestrator is responsible for `session.update_topics_covered()`
after the canonical topic comes back.
"""

from __future__ import annotations

import logging
import re

from studymind.core.config import settings
from studymind.core.exceptions import AgentError, RAGError
from studymind.core.schemas import (
    AnalyzerIntent,
    AnalyzerOutput,
    ProficiencyLevel,
    SourceChunk,
    UserIntent,
)
from studymind.core.session_state import SessionState
from studymind.core.topic_catalog import get_framework_topics
from studymind.prompts import analyzer as prompts
from studymind.rag.retriever import retrieve

from .base import BaseAgent

logger = logging.getLogger(__name__)


# ── LLM helper ────────────────────────────────────────────────────────────────

# Maps settings.llm_provider → settings attribute that holds the matching API key.
# Adding a new provider here is the only change needed to make the Analyzer
# work with it; the rest of the code never references provider-specific keys.
_API_KEY_FOR_PROVIDER: dict[str, str] = {
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "ollama-local": "ollama_api_key",
    "ollama-cloud": "ollama_api_key",
    "google": "gemini_api_key",
}

def _llm_call(prompt: str, *, system: str = "", temperature: float = 0.3) -> str:
    """Thin wrapper around StudyMindLLMClient for single-turn text completions.

    Respects settings.llm_provider and settings.llm_model so this module stays
    provider-agnostic. Joins streamed chunks into a single string — the
    StudyMindLLMClient yields plain strings when no tools are passed.

    The ``temperature`` parameter is accepted for API parity with future
    versions of StudyMindLLMClient.chat(); the current client signature does
    not expose temperature, so it is unused today. Kept in the signature so
    callers do not need to change when the client surface grows.

    Implementation note: the StudyMindLLMClient import is deferred until call
    time. `studymind.core.llm_client` imports `ollama` at module top, which
    is an optional dependency. Lazy importing keeps the analyzer module
    importable in environments where ollama is absent (CI, unit tests with
    mocks); the price is paid only when an LLM call actually happens.
    """
    from studymind.core.llm_client import StudyMindLLMClient

    provider = settings.llm_provider
    api_key_attr = _API_KEY_FOR_PROVIDER.get(provider, "anthropic_api_key")
    api_key = getattr(settings, api_key_attr, None) or ""

    client = StudyMindLLMClient(
        provider=provider,
        model_name=settings.llm_model,
        api_key=api_key,
    )

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    return "".join(
        chunk if isinstance(chunk, str) else chunk.get("content", "")
        for chunk in client.chat(messages, stream=False)
    )


# ── Query-preprocessing helpers (Req 1) ──────────────────────────────────────

_WORD = re.compile(r"\w+")


def _tokens(text: str) -> set[str]:
    """Lower-cased word tokens for set-based matching."""
    return set(_WORD.findall(text.lower()))


def _reformulate(query: str, session: SessionState) -> str:
    """Inject framework context into the retrieval query.

    BGE embeddings are sensitive to the framework token; this cheap prefix
    consistently improves recall over the raw query without any LLM call.
    """
    return f"{session.framework} {query}".strip()


def _is_followup(query: str, catalog: list[str]) -> bool:
    """Decide whether the query is a context-dependent follow-up.

    A bare pronoun match would over-fire on technical English ("tell me more
    about tensors"). We additionally require ABSENCE of any token shared with
    the framework's topic catalog. If the user mentions a known topic name,
    the query stands on its own — no history rewrite needed.
    """
    if not prompts.FOLLOWUP_PATTERN.search(query):
        return False
    q_tokens = _tokens(query)
    catalog_tokens = {tok for entry in catalog for tok in _tokens(entry)}
    return not (q_tokens & catalog_tokens)


def _classify_query_breadth(query: str) -> bool:
    """Classify whether the query asks for broad coverage or a specific answer.

    Uses LLM to determine intent: broad queries ask for comprehensive overview
    or multiple topics ("give me an outline", "learn the fundamentals");
    specific queries focus on a single concept ("what is nn.Module").

    Returns True if broad, False if specific.
    """
    user_prompt = prompts.CLASSIFY_USER_TEMPLATE.format(query=query)
    response = _llm_call(
        user_prompt,
        system=prompts.CLASSIFY_SYSTEM,
        temperature=0.0,  # deterministic classification
    ).lower().strip()
    return "broad" in response


def _format_history(session: SessionState, n_turns: int = 2) -> str:
    """Format the last n_turns of conversation history for the reformulation LLM."""
    history = session.conversation_history[-n_turns * 2 :]
    if not history:
        return "(no prior conversation)"
    return "\n".join(f"{m['role']}: {m['content']}" for m in history)


def _resolve_followup(query: str, session: SessionState) -> str:
    """Rewrite a follow-up question into a self-contained query via the LLM."""
    rendered = prompts.REFORMULATE_USER_TEMPLATE.format(
        history=_format_history(session),
        query=query,
    )
    try:
        rewritten = _llm_call(
            rendered, system=prompts.REFORMULATE_SYSTEM, temperature=0.0
        ).strip()
    except Exception as exc:  # noqa: BLE001 — best-effort path, never fail the turn
        logger.warning("Follow-up reformulation failed (%s); using raw query", exc)
        return query
    return rewritten or query


def _decompose_broad_query(query: str, session: SessionState) -> list[str]:
    """Ask the LLM for `settings.analyzer_subquery_count` focused sub-queries."""
    catalog = get_framework_topics(session.framework)
    rendered = prompts.DECOMPOSE_USER_TEMPLATE.format(
        framework=session.framework,
        query=query,
        catalog="\n".join(f"- {t}" for t in catalog),
        n=settings.analyzer_subquery_count,
    )
    try:
        raw = _llm_call(rendered, system=prompts.DECOMPOSE_SYSTEM, temperature=0.2)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Broad-query decomposition failed (%s); using raw query", exc)
        return [query]

    sub_queries = [line.strip("-• \t") for line in raw.splitlines() if line.strip()]
    return sub_queries[: settings.analyzer_subquery_count] or [query]


def _normalise_scores(chunks: list[dict]) -> list[dict]:
    """Min-max normalise raw reranker scores to [0, 1] for cross-query merging.

    Cross-encoder scores are query-relative: a score of 1.5 from query A is
    not directly comparable to a 1.5 from query B. Without normalisation, an
    "easy" sub-query with consistently high raw scores would dominate the
    merged top-N and defeat the point of decomposition.
    """
    scores = [c["score"] for c in chunks if c.get("score") is not None]
    if not scores:
        return [{**c, "norm_score": 0.0} for c in chunks]
    lo, hi = min(scores), max(scores)
    if hi == lo:
        return [{**c, "norm_score": 1.0} for c in chunks]
    return [{**c, "norm_score": (c["score"] - lo) / (hi - lo)} for c in chunks]


def _retrieve_and_merge(sub_queries: list[str], session: SessionState) -> list[dict]:
    """Run retrieval per sub-query, normalise, dedupe, cap, and return chunks.

    Per-sub-query try/except is intentional: one bad sub-query (RAGError, empty
    store, etc.) must NOT kill the whole pipeline. We only raise AgentError if
    EVERY sub-query fails or returns off-topic chunks.
    """
    threshold = settings.out_of_scope_score_threshold
    surviving: list[list[dict]] = []

    for sub in sub_queries:
        try:
            chunks = retrieve(
                _reformulate(sub, session), top_k=3, return_scores=True
            )
        except RAGError as exc:
            logger.warning("Sub-query retrieval failed for '%s': %s", sub, exc)
            continue
        if not chunks:
            continue

        scored = [c.get("score") for c in chunks if c.get("score") is not None]
        if scored and max(scored) < threshold:
            # Entire sub-query is off-topic; its chunks would only add noise.
            continue
        surviving.append(_normalise_scores(chunks))

    if not surviving:
        raise AgentError(
            "All sub-queries failed retrieval or returned off-topic chunks."
        )

    # Dedupe by (source, section) keeping the highest norm_score.
    best: dict[tuple[str, str], dict] = {}
    for batch in surviving:
        for c in batch:
            key = (c.get("source", ""), c.get("section", ""))
            if key not in best or c["norm_score"] > best[key]["norm_score"]:
                best[key] = c

    merged = sorted(best.values(), key=lambda c: c["norm_score"], reverse=True)
    return merged[: 2 * settings.retriever_top_k]


# ── Topic canonicalisation (Req 5) ───────────────────────────────────────────


def _canonicalize_topic(
    query: str, chunks: list[SourceChunk], session: SessionState
) -> str:
    """Map the raw query to a canonical topic name from the framework catalog.

    Three-stage cascade, cheap first:
      1. Token-subset matching against chunk section breadcrumbs. Section
         metadata may be richer than catalog names (e.g. "torch.nn > Linear"
         contains the tokens of "nn.Linear"). Token-subset handles this
         gracefully where a string prefix check would fail.
      2. Token-overlap between query and catalog — no LLM.
      3. LLM fallback with the catalog as a closed multiple-choice list.

    Stage 3 is rare in practice on a healthy RAG store, since well-named
    chunks almost always carry catalog tokens in their breadcrumb.
    """
    catalog = get_framework_topics(session.framework)
    if not catalog:
        # Defensive: if the catalog is empty, fall back to a clipped raw query.
        return query.strip()[:80] or "Unknown"

    # Stage 1: chunk breadcrumb contains all tokens of a catalog entry.
    for c in chunks[:3]:
        section_tokens = _tokens(c.section)
        if not section_tokens:
            continue
        for canonical in catalog:
            cat_tokens = _tokens(canonical)
            if cat_tokens and cat_tokens.issubset(section_tokens):
                return canonical

    # Stage 2: token overlap between query and catalog (no LLM).
    q_tokens = _tokens(query)
    best = max(catalog, key=lambda t: len(q_tokens & _tokens(t)), default="")
    if best and (q_tokens & _tokens(best)):
        return best

    # Stage 3: LLM fallback.
    rendered = prompts.CANONICALIZE_USER_TEMPLATE.format(
        query=query, catalog="\n".join(f"- {t}" for t in catalog)
    )
    try:
        guess = _llm_call(
            rendered, system=prompts.CANONICALIZE_SYSTEM, temperature=0.0
        ).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM canonicalisation failed (%s); using first catalog entry", exc)
        return catalog[0]

    # Defensive: the LLM might wrap its answer in quotes or add a trailing period.
    guess = guess.strip("\"'`.- ")
    for canonical in catalog:
        if guess.casefold() == canonical.casefold():
            return canonical
    # Fall back to the first catalog entry if the LLM hallucinates.
    logger.info("LLM canonicalisation returned '%s' (not in catalog); using fallback", guess)
    return catalog[0]


# ── Summarisation (Req 3) ────────────────────────────────────────────────────


def _select_template(intent: AnalyzerIntent) -> str:
    """Pick the user-prompt template that matches the requested intent."""
    if intent == UserIntent.GENERATE_MINDMAP:
        return prompts.ANALYZER_USER_TEMPLATE_MINDMAP
    if intent == UserIntent.EXPLAIN_CONCEPT:
        return prompts.ANALYZER_USER_TEMPLATE_CONCEPT_CARD
    return prompts.ANALYZER_USER_TEMPLATE_OVERVIEW


def _format_chunks_for_prompt(chunks: list[SourceChunk]) -> str:
    """Render chunks for inclusion in the LLM user prompt.

    Each chunk is labelled with its section breadcrumb so the LLM can attribute
    facts back to the right area of the docs in its summary.
    """
    if not chunks:
        return "(no documentation chunks available)"
    blocks = []
    for i, c in enumerate(chunks, start=1):
        header = f"[{i}] {c.section or c.source or 'unknown section'}"
        blocks.append(f"{header}\n{c.text}")
    return "\n\n".join(blocks)


def _format_covered_topics(session: SessionState) -> str:
    """Render the learner's already-studied topics as a context block."""
    covered = sorted({t for t in session.topics_covered if t})
    if not covered:
        return "The learner is starting fresh — no prior topics covered."
    return (
        "The learner has already studied these topics; assume familiarity and "
        "do not re-explain them in depth: " + ", ".join(covered)
    )


def _summarise(
    topic: str,
    chunks: list[SourceChunk],
    session: SessionState,
    intent: AnalyzerIntent,
    is_weak_area: bool,
) -> str:
    """Run the level- and intent-conditioned summarisation LLM call."""
    level = (
        session.target_level
        if isinstance(session.target_level, ProficiencyLevel)
        else ProficiencyLevel(session.target_level)
    )
    level_guidance = prompts.LEVEL_GUIDANCE.get(
        level, prompts.LEVEL_GUIDANCE[ProficiencyLevel.BEGINNER]
    )
    system_prompt = prompts.ANALYZER_SYSTEM.format(
        level_guidance=level_guidance,
        reinforcement_note=prompts.REINFORCEMENT_NOTE if is_weak_area else "",
    )
    template = _select_template(intent)
    user_prompt = template.format(
        topic=topic,
        chunks=_format_chunks_for_prompt(chunks),
        covered_topics_block=_format_covered_topics(session),
    )
    try:
        return _llm_call(user_prompt, system=system_prompt, temperature=0.3).strip()
    except Exception as exc:
        raise AgentError(f"Analyzer summarisation failed: {exc}") from exc


# ── Agent ─────────────────────────────────────────────────────────────────────


class AnalyzerAgent(BaseAgent):
    """Retrieves and summarises documentation context for a given query.

    The agent is stateless across calls; all per-user data flows through the
    `session` argument. This makes it trivial to unit-test (patch `_llm_call`
    + `retrieve` and call `run()` directly) and safe to share across requests.
    """

    def run(
        self,
        query: str,
        session: SessionState,
        *,
        intent: AnalyzerIntent = UserIntent.GET_OVERVIEW,
    ) -> AnalyzerOutput:
        """Resolve a user question into a structured AnalyzerOutput.

        Args:
            query: Raw user message.
            session: Per-user runtime state. Read-only inside the analyzer —
                the Orchestrator is responsible for updating topics_covered
                using the returned canonical topic.
            intent: Which downstream consumer the summary is shaped for.
                Restricted to the three analyzer-relevant intents via the
                `AnalyzerIntent` Literal type alias.

        Returns:
            AnalyzerOutput with canonical topic, level-calibrated summary,
            cited chunks, and the in-scope / weak-area flags.

        Raises:
            AgentError: If retrieval fails for every sub-query, if the
                summarisation LLM call fails, or if the catalog is empty
                AND no chunks can be retrieved.
        """
        catalog = get_framework_topics(session.framework)

        # 1. Preprocess query (Req 1)
        is_broad = _classify_query_breadth(query)
        if not is_broad and _is_followup(query, catalog):
            query = _resolve_followup(query, session)

        # 2. Retrieve
        try:
            if is_broad:
                sub_queries = _decompose_broad_query(query, session)
                chunks_raw = _retrieve_and_merge(sub_queries, session)
            else:
                chunks_raw = retrieve(
                    _reformulate(query, session), return_scores=True
                )
        except RAGError as exc:
            raise AgentError(f"Analyzer retrieval failed: {exc}") from exc

        # Drop merge-only helper keys before constructing the Pydantic model so
        # SourceChunk(**c) only sees fields it knows about.
        chunk_models = [
            SourceChunk(
                text=c["text"],
                source=c.get("source", ""),
                url=c.get("url", ""),
                section=c.get("section", ""),
                score=c.get("score"),
            )
            for c in chunks_raw
        ]

        # 3. Out-of-scope check — BEFORE canonicalisation. If chunks are noise
        #    we don't want to spend an LLM call (or a token-subset scan) on
        #    metadata that will be discarded.
        scored = [c.score for c in chunk_models if c.score is not None]
        if scored and max(scored) < settings.out_of_scope_score_threshold:
            return AnalyzerOutput(
                topic=query.strip()[:80] or "Unknown",
                summary=prompts.OUT_OF_SCOPE_TEMPLATE.format(
                    query=query, framework=session.framework
                ),
                source_chunks=[],
                is_in_scope=False,
                intent=intent,
                is_weak_area=False,
            )

        # 4. Canonicalize topic (Req 5).
        # Skip canonicalization for broad queries: by construction they span
        # multiple topics, so collapsing the result to ONE catalog entry
        # (whichever happens to match the first chunk's section) defeats the
        # decomposition we just did. Worse, the topic catalog is sourced from
        # raw chunk section breadcrumbs (see core/topic_catalog._from_rag),
        # so Stage 1 would trivially echo back the first chunk's section as
        # the "canonical" topic — and the summarisation LLM would then zoom
        # in on that narrow section instead of producing a broad overview.
        # Using the framework name as the topic gives the LLM a generic
        # anchor and lets the diverse chunks drive the overview content.
        if is_broad:
            topic = session.framework
        else:
            topic = _canonicalize_topic(query, chunk_models, session)

        # 5. Weak-area reinforcement (Req 6)
        weak_areas = {w.lower() for w in session.get_weak_areas()}
        is_weak = topic.lower() in weak_areas
        if is_weak:
            try:
                extra = retrieve(
                    f"{session.framework} {topic} fundamentals basics",
                    top_k=settings.analyzer_reinforcement_chunks,
                    return_scores=True,
                )
                extra_models = [
                    SourceChunk(
                        text=c["text"],
                        source=c.get("source", ""),
                        url=c.get("url", ""),
                        section=c.get("section", ""),
                        score=c.get("score"),
                    )
                    for c in extra
                ]
                seen = {(c.source, c.section) for c in chunk_models}
                for em in extra_models:
                    if (em.source, em.section) not in seen:
                        chunk_models.append(em)
                        seen.add((em.source, em.section))
            except RAGError as exc:
                # Reinforcement is best-effort; never fail the main turn over it.
                logger.warning("Weak-area reinforcement retrieval failed: %s", exc)

        # 6. Summarise (Req 3)
        summary = _summarise(topic, chunk_models, session, intent, is_weak)

        return AnalyzerOutput(
            topic=topic,
            summary=summary,
            source_chunks=chunk_models,
            is_in_scope=True,
            intent=intent,
            is_weak_area=is_weak,
        )
