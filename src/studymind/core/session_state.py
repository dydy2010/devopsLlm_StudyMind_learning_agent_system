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

from studymind.core.schemas import ExamEntry, ProficiencyLevel, UserIntent
from studymind.prompts.app import APP_SYSTEM


@dataclass
class TopicPerformance:
    """Minimal per-topic learning stats used by the scheduler and progress view."""

    topic: str
    attempts: int = 0
    correct: int = 0
    last_attempted: date | None = None  # used by scheduler (spaced repetition) and progress (streak)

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

    # Exam checkpoints registered by the user (separate from `deadline`).
    exam_registry: list[ExamEntry] = field(default_factory=list)

    # Unique sorted list of dates on which the user did any activity.
    # Used by the progress tracker for streak computation.
    activity_dates: list[date] = field(default_factory=list)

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
        today = date.today()
        perf.last_attempted = today
        self._mark_activity(today)

    def _mark_activity(self, day: date) -> None:
        """Record that the user was active on the given day (deduplicated)."""
        if day not in self.activity_dates:
            self.activity_dates.append(day)
            self.activity_dates.sort()

    # ── exam registry ────────────────────────────────────────────────────────

    def add_exam(self, exam: ExamEntry) -> None:
        """Add or replace an exam entry by subject (case-insensitive)."""
        existing = self._find_exam_index(exam.subject)
        if existing is not None:
            self.exam_registry[existing] = exam
        else:
            self.exam_registry.append(exam)

    def remove_exam(self, subject: str) -> bool:
        """Remove an exam by subject. Return True if something was removed."""
        idx = self._find_exam_index(subject)
        if idx is None:
            return False
        del self.exam_registry[idx]
        return True

    def list_exams(self) -> list[ExamEntry]:
        """Return all exams sorted by date (earliest first)."""
        return sorted(self.exam_registry, key=lambda e: e.exam_date)

    def get_next_exam(self, today: date | None = None) -> ExamEntry | None:
        """Return the next upcoming exam (today or later), or None."""
        reference = today or date.today()
        upcoming = [e for e in self.exam_registry if e.exam_date >= reference]
        if not upcoming:
            return None
        return min(upcoming, key=lambda e: e.exam_date)

    def _find_exam_index(self, subject: str) -> int | None:
        target = subject.strip().casefold()
        for i, exam in enumerate(self.exam_registry):
            if exam.subject.strip().casefold() == target:
                return i
        return None

    def is_initialised(self) -> bool:
        """Return whether the minimum onboarding data is present."""
        return bool(self.framework and self.deadline)

    def add_system_prompt(self) -> None:
        system = APP_SYSTEM.format(
            framework=self.framework,
            deadline=self.deadline,
            level=self.target_level,
        )
        self.conversation_history.insert(0, {"role": "system", "content": system})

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
        """Add a topic once, using case-insensitive deduplication.

        Also marks today as an active day for streak tracking, since any
        topic engagement counts as learning activity.
        """
        normalised = topic.strip()
        if not normalised:
            return
        seen = {t.casefold() for t in self.topics_covered}
        if normalised.casefold() not in seen:
            self.topics_covered.append(normalised)
        self._mark_activity(date.today())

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

        # Exam-registry intents do not require onboarding — the user can register
        # exams before picking a framework. List/remove also work standalone.
        if resolved_intent in {
            UserIntent.REGISTER_EXAM,
            UserIntent.LIST_EXAMS,
            UserIntent.REMOVE_EXAM,
        }:
            return True

        if resolved_intent in {
            UserIntent.SCHEDULE_SESSION,
            UserIntent.GENERATE_MINDMAP,
            UserIntent.PRACTICE_MCQ,
            UserIntent.EXPLAIN_CONCEPT,
        }:
            return self.is_initialised()

        if resolved_intent == UserIntent.CHECK_PROGRESS:
            return self.is_initialised()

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
                k: {
                    "topic": v.topic,
                    "attempts": v.attempts,
                    "correct": v.correct,
                    "last_attempted": v.last_attempted.isoformat() if v.last_attempted else None,
                }
                for k, v in self.performance.items()
            },
            "exam_registry": [
                {
                    "subject": e.subject,
                    "exam_date": e.exam_date.isoformat(),
                    "topics": list(e.topics),
                }
                for e in self.exam_registry
            ],
            "activity_dates": [d.isoformat() for d in self.activity_dates],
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
            last_raw = v.get("last_attempted")
            tp = TopicPerformance(
                topic=v["topic"],
                attempts=v["attempts"],
                correct=v["correct"],
                last_attempted=date.fromisoformat(last_raw) if last_raw else None,
            )
            state.performance[k] = tp
        for e in data.get("exam_registry", []):
            state.exam_registry.append(
                ExamEntry(
                    subject=e["subject"],
                    exam_date=date.fromisoformat(e["exam_date"]),
                    topics=list(e.get("topics", [])),
                )
            )
        for d in data.get("activity_dates", []):
            state.activity_dates.append(date.fromisoformat(d))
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
