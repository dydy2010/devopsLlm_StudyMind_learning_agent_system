"""Custom exception hierarchy for StudyMind."""


class StudyMindError(Exception):
    """Base exception for all StudyMind errors."""


class AgentError(StudyMindError):
    """Raised when an agent fails to produce a valid output."""


class RAGError(StudyMindError):
    """Raised when the RAG pipeline fails (ingestion, retrieval, embedding)."""


class LLMError(StudyMindError):
    """Raised on LLM API failure after retries."""


class SessionError(StudyMindError):
    """Raised on invalid session state transitions."""
