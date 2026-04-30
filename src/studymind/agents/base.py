"""
BaseAgent abstract class.
Owner: Robin Girardin

All agents inherit from BaseAgent and implement `run()`.
"""

from abc import ABC, abstractmethod
from typing import Any


class BaseAgent(ABC):
    """Abstract base class for all StudyMind agents."""

    @abstractmethod
    def run(self, *args: Any, **kwargs: Any) -> Any:
        """Execute the agent's primary task and return a typed result."""

    def validate_output(self, output: Any) -> bool:
        """
        Optional override: validate the agent's output before returning.
        Returns True if valid, False otherwise.
        """
        return output is not None
