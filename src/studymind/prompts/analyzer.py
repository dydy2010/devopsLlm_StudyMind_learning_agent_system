"""
Prompts for Analyzer Agent — SM-012
Owner: Andrin Kohler
"""

ANALYZER_SYSTEM = (
    "You are an expert technical educator. Summarise the given documentation chunks concisely."
)

ANALYZER_USER_TEMPLATE = """\
Given the following documentation chunks:
{chunks}

Summarise the topic '{topic}' in 3-5 sentences.
"""
