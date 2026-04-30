"""Markdown chunking — turns crawled pages into retrieval-sized pieces.

We use RecursiveCharacterTextSplitter walked over markdown-aware separators.
Order matters: the splitter only falls back to the next separator when the
current one yields chunks larger than chunk_size. By trying "\\n## " and
"\\n### " first we keep H2/H3 section boundaries intact when possible, so a
chunk is more likely to be self-contained on one topic. This noticeably
improves retrieval coherence over fixed-character chunking.
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_markdown(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
        length_function=len,
    )
    return splitter.split_text(text)
