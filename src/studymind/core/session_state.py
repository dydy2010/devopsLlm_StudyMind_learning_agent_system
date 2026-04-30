"""
Session state — SM-031
Owner: Dongyuan Gao (implementation), Robin Girardin (definition)

Lightweight, JSON-serialisable session object passed to every agent call.
Persisted between Streamlit reruns via st.session_state.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from studymind.core.schemas import ProficiencyLevel


@dataclass
class TopicPerformance:
    topic: str
    attempts: int = 0
    correct: int = 0

    @property
    def score(self) -> float:
        return self.correct / self.attempts if self.attempts > 0 else 0.0

    @property
    def is_weak(self) -> bool:
        return self.attempts >= 2 and self.score < 0.6


@dataclass
class SessionState:
    framework: str = ""
    target_level: ProficiencyLevel = ProficiencyLevel.BEGINNER
    deadline: date | None = None
    topics_covered: list[str] = field(default_factory=list)
    performance: dict[str, TopicPerformance] = field(default_factory=dict)
    conversation_history: list[dict] = field(default_factory=list)

    # ── helpers ───────────────────────────────────────────────────────────────

    def get_weak_areas(self) -> list[str]:
        """Return topics where the user is consistently underperforming."""
        return [t for t, p in self.performance.items() if p.is_weak]

    def record_mcq_result(self, topic: str, correct: bool) -> None:
        if topic not in self.performance:
            self.performance[topic] = TopicPerformance(topic=topic)
        perf = self.performance[topic]
        perf.attempts += 1
        if correct:
            perf.correct += 1

    def is_initialised(self) -> bool:
        return bool(self.framework and self.deadline)

    # ── serialisation ─────────────────────────────────────────────────────────

    def to_json(self) -> str:
        data = {
            "framework": self.framework,
            "target_level": self.target_level.value,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "topics_covered": self.topics_covered,
            "performance": {
                k: {"topic": v.topic, "attempts": v.attempts, "correct": v.correct}
                for k, v in self.performance.items()
            },
            "conversation_history": self.conversation_history,
        }
        return json.dumps(data, indent=2)

    @classmethod
    def from_json(cls, raw: str) -> SessionState:
        data = json.loads(raw)
        state = cls(
            framework=data["framework"],
            target_level=ProficiencyLevel(data["target_level"]),
            deadline=date.fromisoformat(data["deadline"]) if data["deadline"] else None,
            topics_covered=data.get("topics_covered", []),
            conversation_history=data.get("conversation_history", []),
        )
        for k, v in data.get("performance", {}).items():
            tp = TopicPerformance(topic=v["topic"], attempts=v["attempts"], correct=v["correct"])
            state.performance[k] = tp
        return state

    def save(self, path: Path) -> None:
        path.write_text(self.to_json())

    @classmethod
    def load(cls, path: Path) -> SessionState:
        return cls.from_json(path.read_text())
