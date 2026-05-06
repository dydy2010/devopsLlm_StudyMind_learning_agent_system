"""Generator agent — RAG over the per-topic ChromaDB collection.

Embeds the user's query with the SAME model used at index time, retrieves the
top-k chunks, and asks the LLM to produce study material in the format chosen
by the user (summaries / questions / flashcards / direct answer).

Critical: we pass query_embeddings=, never query_texts=. Using query_texts=
would trigger ChromaDB's default embedding model (all-MiniLM-L6-v2), which is
incompatible with our nomic-embed-text document vectors.
"""

import logging

from back_up_original_adrin.config import LLM_MODEL, llm
from back_up_original_adrin.state import State
from back_up_original_adrin.utils.chroma import get_or_create_collection
from back_up_original_adrin.utils.embeddings import embed_batch

logger = logging.getLogger(__name__)


def _system_prompt_for(study_type: str, chunks: list[str]) -> str:
    intro = {
        "summaries": (
            "You are a study tutor. Produce a concise, well-structured summary "
            "of the topic that answers the learner's question, grounded ONLY in "
            "the documentation excerpts below."
        ),
        "questions": (
            "You are a study tutor. Generate 3-5 practice questions about the "
            "learner's question, each followed by a short reference answer. Use "
            "ONLY the documentation excerpts below."
        ),
        "flashcards": (
            "You are a study tutor. Produce 5-8 flashcards in the format "
            "'Q: ...\\nA: ...' grounded ONLY in the documentation excerpts below."
        ),
    }.get(
        study_type,
        "You are a study tutor. Answer the learner's question using ONLY the "
        "documentation excerpts below. If the answer is not present, say so.",
    )

    context_blocks = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(chunks))
    return f"{intro}\n\nDocumentation excerpts:\n{context_blocks}"


def generate(query: str, state: State) -> str:
    if not state.get("topic"):
        return "No topic loaded yet — let me know what you want to study first."

    collection = get_or_create_collection(state["topic"])
    query_embedding = embed_batch([query])[0]

    # TODO: tune n_results — larger gives more context but eats context window.
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=5,
    )
    chunks: list[str] = (results.get("documents") or [[]])[0]

    if not chunks:
        return (
            "I couldn't find relevant documentation for that question. "
            "Try rephrasing or asking about a different aspect of the topic."
        )

    system_prompt = _system_prompt_for(state.get("study_type", ""), chunks)

    # Truncate to the last 6 messages to keep context size predictable on
    # local models (Qwen3:30b at 32k). Adjust if the model has more headroom.
    recent_history = state["history"][-6:]
    completion = llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            *recent_history,
        ],
    )
    return completion.choices[0].message.content or ""