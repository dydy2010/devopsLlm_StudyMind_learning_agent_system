"""
Session state — SM-031
Owner: Dongyuan Gao (implementation), Robin Girardin (definition)

Lightweight, JSON-serialisable session object passed to every agent call.
Persisted in the frontend session layer; currently stored in Chainlit user_session
for chat-time continuity and serialisable for later disk/session persistence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from studymind.core.schemas import ProficiencyLevel, UserIntent


@dataclass
class TopicPerformance:
    """Minimal per-topic learning stats used by the scheduler and progress view."""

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
    """Per-user runtime state shared across onboarding, chat, and scheduling.

    Keep this object focused on learner/session data, not infrastructure state
    or large generated artefacts. Agents should read from it, compute results,
    and return typed outputs separately.
    """

    # Learner profile collected during onboarding.
    framework: str = ""
    target_level: ProficiencyLevel = ProficiencyLevel.BEGINNER
    deadline: date | None = None

    # Lightweight progress memory used by scheduler/progress checks.
    topics_covered: list[str] = field(default_factory=list)
    performance: dict[str, TopicPerformance] = field(default_factory=dict)

    # Short rolling chat memory for orchestrator context.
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
        """Return whether the minimum onboarding data is present."""
        return bool(self.framework and self.deadline)

    def add_conversation_turn(
        self,
        user_message: str,
        assistant_message: str,
        intent: UserIntent | str,
        *,
        max_turns: int = 10,
    ) -> None:
        """Append one user/assistant turn and keep only recent turns.

        Args:
            user_message: Raw user message.
            assistant_message: Assistant response.
            intent: Classified intent for the assistant response.
            max_turns: Maximum number of turns to keep in history.
        """
        intent_value = intent.value if isinstance(intent, UserIntent) else str(intent)
        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append(
            {"role": "assistant", "content": assistant_message, "intent": intent_value}
        )

        max_messages = max(0, max_turns) * 2
        if len(self.conversation_history) > max_messages:
            self.conversation_history = self.conversation_history[-max_messages:]

    def update_topics_covered(self, topic: str) -> None:
        """Add a topic once, using case-insensitive deduplication."""
        normalised = topic.strip()
        if not normalised:
            return
        seen = {t.casefold() for t in self.topics_covered}
        if normalised.casefold() not in seen:
            self.topics_covered.append(normalised)

    def is_ready_for_intent(self, intent: UserIntent | str) -> bool:
        """Return whether current state has enough data for a given intent."""
        resolved_intent: UserIntent
        if isinstance(intent, UserIntent):
            resolved_intent = intent
        else:
            try:
                resolved_intent = UserIntent(intent)
            except ValueError:
                return False

        if resolved_intent in {UserIntent.GET_OVERVIEW, UserIntent.UNKNOWN}:
            return True

        if resolved_intent in {
            UserIntent.SCHEDULE_SESSION,
            UserIntent.GENERATE_MINDMAP,
            UserIntent.PRACTICE_MCQ,
            UserIntent.EXPLAIN_CONCEPT,
        }:
            return self.is_initialised()

        if resolved_intent == UserIntent.CHECK_PROGRESS:
            has_activity = bool(self.topics_covered or self.performance)
            return self.is_initialised() and has_activity

        return False

    # ── serialisation ─────────────────────────────────────────────────────────

    def to_json(self) -> str:
        """Serialize to JSON so the session can survive app reruns/reloads."""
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


# Next-step extension plan
# 1. Add dated study events if you want streaks, timelines, or richer analytics.
#    Example shape: {date, topic, activity_type, score}.
# 2. Extend TopicPerformance with scheduler fields like last_seen and easiness
#    if you move from weak-area detection to real spaced repetition.
# 3. Add a small current_context field such as active_document_id or current_topic
#    if the orchestrator needs stronger continuity across uploads and chats.
# 4. Keep generated outputs like full summaries, mind maps, or MCQ sets out of
#    SessionState unless they are explicitly needed across reruns; store only
#    small references or recent selections to keep state stable and simple.
