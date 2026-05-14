"""
Exam command parser — used by the Orchestrator.
Owner: Dongyuan Gao

Parses chat-based commands for the exam registry:
  * "register exam: <subject>, date: YYYY-MM-DD, topics: t1, t2, ..."
  * "remove exam: <subject>"
  * "list exams" / "show my exams"  (no parse — handled by intent only)

The parser is intentionally strict on the date format (YYYY-MM-DD) so the
user always gets the same predictable contract. Subject and topics are
free text. On failure the parser returns None and the orchestrator replies
with a clear format hint.
"""

from __future__ import annotations

import re
from datetime import date

from studymind.core.schemas import ExamEntry

# Expected format examples:
#   register exam: Deep Learning, date: 2026-06-15, topics: CNN, RNN
#   register exam Deep Learning, date 2026-06-15
#   Register Exam: MLOps, Date: 2026-06-20, Topics: Docker, CI/CD
_REGISTER_PATTERN = re.compile(
    r"register\s+exam[:\s]+"          # "register exam" + separator
    r"(?P<subject>[^,]+?)\s*,\s*"     # subject (everything up to first comma)
    r"date[:\s]+(?P<date>\d{4}-\d{2}-\d{2})"  # ISO date
    r"(?:\s*,\s*topics[:\s]+(?P<topics>.+))?",  # optional topics
    re.IGNORECASE,
)

_REMOVE_PATTERN = re.compile(
    r"(?:remove|delete)\s+exam[:\s]+(?P<subject>.+)",
    re.IGNORECASE,
)


REGISTER_FORMAT_HINT = (
    "To register an exam, send a message in this format:\n"
    "`register exam: <subject>, date: YYYY-MM-DD, topics: t1, t2, ...`\n\n"
    "Example: `register exam: Deep Learning, date: 2026-06-15, topics: CNN, RNN, transformers`"
)

REMOVE_FORMAT_HINT = (
    "To remove an exam, send: `remove exam: <subject>`.\n"
    "Example: `remove exam: Deep Learning`"
)


def parse_register_exam(message: str) -> ExamEntry | None:
    """Try to extract an ExamEntry from a user message.

    Returns None if the message doesn't match the expected format or the
    date is invalid (e.g. 2026-02-30). The orchestrator turns None into a
    friendly hint that re-states the expected format.
    """
    match = _REGISTER_PATTERN.search(message)
    if match is None:
        return None
    try:
        exam_date = date.fromisoformat(match.group("date"))
    except ValueError:
        return None

    topics_raw = match.group("topics") or ""
    topics = [t.strip() for t in topics_raw.split(",") if t.strip()]

    subject = match.group("subject").strip()
    if not subject:
        return None

    return ExamEntry(subject=subject, exam_date=exam_date, topics=topics)


def parse_remove_exam(message: str) -> str | None:
    """Extract the exam subject the user wants to remove. None on failure."""
    match = _REMOVE_PATTERN.search(message)
    if match is None:
        return None
    subject = match.group("subject").strip().rstrip(".!?,")
    return subject or None
