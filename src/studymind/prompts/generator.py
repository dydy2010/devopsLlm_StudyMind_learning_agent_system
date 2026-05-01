"""
Prompts for Generator Agent — SM-020, SM-021, SM-022
Owner: Semrawit Haile
"""

MINDMAP_SYSTEM = "You are an expert technical educator. Generate a valid Mermaid mind map diagram."

MINDMAP_USER_TEMPLATE = """\
Create a Mermaid mind map for the topic '{topic}' based on the context below:

{summary}
"""

MCQ_SYSTEM = (
    "You are an expert technical educator. Generate high-quality multiple-choice questions."
)

MCQ_USER_TEMPLATE = """\
Generate {n} multiple-choice questions for the topic '{topic}'.

Context:
{summary}

For each question provide A-D choices, the correct answer label, and a brief explanation.
"""

CONCEPT_CARD_SYSTEM = (
    "You are an expert technical educator. Explain concepts clearly with minimal code examples."
)

CONCEPT_CARD_USER_TEMPLATE = """\
Explain the concept '{concept}' in 2-3 sentences, provide a minimal Python code snippet,
and list up to 3 related concepts.

Context:
{summary}
"""
