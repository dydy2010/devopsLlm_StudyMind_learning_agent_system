"""Batched embedding helper — the only place we call llm.embeddings.create().

Always use embed_batch() rather than calling the API per chunk. A 50-page crawl
typically produces ~250 chunks; one HTTP call per chunk turns that into 250
sequential round trips (~10 s on localhost, more on a cold Ollama). Sending
input as a list collapses that to ceil(N / batch_size) calls — roughly an order
of magnitude faster on the same hardware.
"""

from back_up_original_adrin.config import EMBED_MODEL, llm


def embed_batch(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    embeddings: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = llm.embeddings.create(model=EMBED_MODEL, input=batch)
        embeddings.extend(item.embedding for item in response.data)
    return embeddings
