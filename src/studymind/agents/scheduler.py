"""
Scheduler Agent — SM-041
Owner: Dongyuan Gao

Builds a learning plan from session state using the Ebbinghaus Forgetting
Curve as the spaced-repetition backbone.

Design highlights:
  * Deterministic by default — no LLM call needed to produce a valid plan.
  * Optional LLM polish (Step 3b) — injected `StudyMindLLMClient` enables a
    natural-language enhancement step; failure falls back to deterministic.
  * Honours both `session.deadline` (overall framework mastery) and
    `session.exam_registry` (exam checkpoints). Planning horizon is the
    earliest of the two.
  * Pulls available topics from the RAG store via `core.topic_catalog`;
    falls back to a curated list when RAG is empty.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING

from studymind.core.schemas import ActivityType, LearningPlan, ScheduledSession
from studymind.core.session_state import SessionState
from studymind.core.topic_catalog import get_framework_topics

from .base import BaseAgent

if TYPE_CHECKING:
    from studymind.core.llm_client import StudyMindLLMClient

logger = logging.getLogger(__name__)


@dataclass
class SchedulerConfig:
    """Tunable knobs for the scheduler.

    Defaults are sensible for an MVP PyTorch learner with a typical 2–6 week
    deadline. All offsets are in days, durations in minutes.
    """

    # Activity-type feature gates (flip when the corresponding agent ships).
    enable_mcq_sessions: bool = False     # set True once GeneratorAgent.generate_mcq is ready
    enable_llm_enhanced: bool = False     # set True to invoke LLM polish in run()

    # Ebbinghaus-inspired review schedule for NEW topics (offsets in days
    # from the day the topic is first studied).
    review_offsets_days: list[int] = field(default_factory=lambda: [1, 3, 7, 30])

    # Accelerated review schedule for WEAK topics, anchored on today.
    weak_review_offsets_days: list[int] = field(default_factory=lambda: [0, 2, 5])

    # Estimated session durations (minutes).
    new_topic_duration_min: int = 30
    review_duration_min: int = 20
    recap_duration_min: int = 45

    # How many top weak areas to include in the final pre-deadline recap.
    final_recap_top_n: int = 3


class SchedulerAgent(BaseAgent):
    """Generates a personalised learning schedule up to the user's deadline."""

    def __init__(
        self,
        llm_client: "StudyMindLLMClient | None" = None,
        config: SchedulerConfig | None = None,
    ) -> None:
        """Create a scheduler with optional LLM enhancement.

        Args:
            llm_client: Optional injected LLM client. When provided AND
                `config.enable_llm_enhanced` is True, the deterministic plan
                is polished by the LLM. Failure falls back silently.
            config: Tunable parameters. Default is sensible for MVP.
        """
        self.llm = llm_client
        self.config = config or SchedulerConfig()

    def run(self, session: SessionState) -> LearningPlan:
        """Build a learning plan from the current session state.

        Args:
            session: Current SessionState with framework, deadline,
                topics_covered, performance, and exam_registry.

        Returns:
            LearningPlan with scheduled sessions sorted by date and the
            prioritised list of weak areas.
        """
        plan = self._build_plan_deterministic(session)

        if self.llm is not None and self.config.enable_llm_enhanced:
            try:
                plan = self._polish_with_llm(plan, session)
            except Exception as exc:  # noqa: BLE001 — fallback must never crash
                logger.warning("LLM polish failed (%s) — using deterministic plan", exc)

        return plan

    # ── deterministic core ────────────────────────────────────────────────────

    def _build_plan_deterministic(self, session: SessionState) -> LearningPlan:
        """Pure-Python plan builder. No network, no LLM, fully testable."""
        today = date.today()
        horizon = self._compute_horizon(session, today)

        days_available = (horizon - today).days
        if days_available <= 0:
            logger.info("Planning horizon is today or in the past — empty plan returned.")
            return LearningPlan(sessions=[], weak_areas_prioritised=session.get_weak_areas())

        # Universe of topics: from RAG/fallback + custom topics in exam registry.
        universe = self._collect_topic_universe(session)

        weak_areas = session.get_weak_areas()
        covered_set = {t.casefold() for t in session.topics_covered}
        weak_set = {t.casefold() for t in weak_areas}

        # Topics that are still NEW: in universe, not covered, not weak.
        new_topics = sorted(
            t for t in universe
            if t.casefold() not in covered_set and t.casefold() not in weak_set
        )

        sessions: list[ScheduledSession] = []

        # 1. Schedule new topics one-per-day, plus their Ebbinghaus reviews.
        # Skip entirely when only 1 day is left: starting a brand-new topic the
        # day before an exam (or deadline) is poor study practice. Reviews and
        # RECAP sessions (steps 2–4) still run on that final day.
        for day_offset, topic in enumerate(new_topics):
            if day_offset >= days_available or days_available <= 1:
                break
            study_date = today + timedelta(days=day_offset)
            sessions.append(
                ScheduledSession(
                    session_date=study_date,
                    topic=topic,
                    activity_type=ActivityType.STUDY,
                    estimated_duration_min=self.config.new_topic_duration_min,
                )
            )
            sessions.extend(
                self._build_reviews_for_topic(topic, study_date, horizon)
            )

        # 2. Accelerated reviews for weak topics, anchored on today.
        for topic in weak_areas:
            for offset in self.config.weak_review_offsets_days:
                review_date = today + timedelta(days=offset)
                if review_date > horizon:
                    continue
                sessions.append(
                    ScheduledSession(
                        session_date=review_date,
                        topic=topic,
                        activity_type=ActivityType.REVIEW,
                        estimated_duration_min=self.config.review_duration_min,
                    )
                )

        # 3. Exam-day awareness: RECAP exam topics the day before each exam.
        for exam in session.exam_registry:
            recap_date = exam.exam_date - timedelta(days=1)
            if not (today <= recap_date <= horizon):
                continue
            for topic in exam.topics:
                sessions.append(
                    ScheduledSession(
                        session_date=recap_date,
                        topic=topic,
                        activity_type=ActivityType.RECAP,
                        estimated_duration_min=self.config.recap_duration_min,
                    )
                )

        # 4. Final pre-deadline recap of top weak areas.
        if days_available >= 2 and weak_areas:
            recap_date = horizon - timedelta(days=1)
            for topic in weak_areas[: self.config.final_recap_top_n]:
                sessions.append(
                    ScheduledSession(
                        session_date=recap_date,
                        topic=topic,
                        activity_type=ActivityType.RECAP,
                        estimated_duration_min=self.config.recap_duration_min,
                    )
                )

        # 5. Deduplicate and sort.
        sessions = self._dedupe_sessions(sessions)
        sessions.sort(key=lambda s: (s.session_date, s.topic, s.activity_type.value))

        return LearningPlan(
            sessions=sessions,
            weak_areas_prioritised=weak_areas,
        )

    def _compute_horizon(self, session: SessionState, today: date) -> date:
        """Earliest of: framework deadline, next upcoming exam date.

        If neither is set, returns today (the caller will short-circuit to an
        empty plan). Sessions only require `deadline` to be present because
        `is_ready_for_intent(SCHEDULE_SESSION)` already gates on initialisation.
        """
        horizon = session.deadline or today
        next_exam = session.get_next_exam(today)
        if next_exam is not None and next_exam.exam_date < horizon:
            horizon = next_exam.exam_date
        return horizon

    def _collect_topic_universe(self, session: SessionState) -> list[str]:
        """All known topics: framework catalogue + custom topics from exams."""
        topics: set[str] = set(get_framework_topics(session.framework or "pytorch"))
        for exam in session.exam_registry:
            for topic in exam.topics:
                stripped = topic.strip()
                if stripped:
                    topics.add(stripped)
        return sorted(topics)

    def _build_reviews_for_topic(
        self,
        topic: str,
        study_date: date,
        horizon: date,
    ) -> list[ScheduledSession]:
        """Generate Ebbinghaus review sessions for a topic studied on study_date."""
        reviews: list[ScheduledSession] = []
        for offset in self.config.review_offsets_days:
            review_date = study_date + timedelta(days=offset)
            if review_date > horizon:
                continue
            reviews.append(
                ScheduledSession(
                    session_date=review_date,
                    topic=topic,
                    activity_type=ActivityType.REVIEW,
                    estimated_duration_min=self.config.review_duration_min,
                )
            )
        return reviews

    def _dedupe_sessions(
        self, sessions: list[ScheduledSession]
    ) -> list[ScheduledSession]:
        """Collapse exact duplicates (same date + topic + activity type).

        The simple stacking strategy above can occasionally create duplicates
        (e.g. weak-topic review + Ebbinghaus review of a re-studied topic).
        Keeping the first occurrence is fine for MVP — they carry identical
        semantics.
        """
        seen: set[tuple[date, str, str]] = set()
        unique: list[ScheduledSession] = []
        for s in sessions:
            key = (s.session_date, s.topic.casefold(), s.activity_type.value)
            if key in seen:
                continue
            seen.add(key)
            unique.append(s)
        return unique

    # ── LLM polish (Step 3b — wired but disabled by default) ──────────────────

    def _polish_with_llm(self, plan: LearningPlan, session: SessionState) -> LearningPlan:
        """Optional natural-language polish step. Implemented in Step 3b.

        Currently a no-op placeholder so the flow is wired end-to-end. When
        Step 3b lands it will format the plan + session as a prompt, parse
        the LLM response, and return an enhanced LearningPlan. Failures here
        are caught upstream in `run()` and the deterministic plan is used.
        """
        # TODO(Step 3b): use prompts.scheduler.SCHEDULER_USER_TEMPLATE and
        # self.llm.chat(...) to produce a polished plan.
        return plan


# ── Markdown rendering (consumed by Orchestrator in Step 5) ──────────────────


_ACTIVITY_ICONS: dict[ActivityType, str] = {
    ActivityType.STUDY: "📖 Study",
    ActivityType.REVIEW: "🔁 Review",
    ActivityType.RECAP: "🎯 Recap",
    ActivityType.PRACTICE_MCQ: "❓ MCQ",
}


def format_plan_as_markdown(
    plan: LearningPlan,
    session: SessionState | None = None,
    today: date | None = None,
) -> str:
    """Render a LearningPlan as a self-contained markdown block.

    The orchestrator embeds this in `OrchestratorResponse.message` so the
    frontend can render it directly without coordinating on a Chainlit
    element. The format is deliberately conservative (one table) so it works
    in any markdown renderer.
    """
    reference = today or date.today()
    if not plan.sessions:
        return (
            "📅 **Learning plan**\n\n"
            "_No sessions could be scheduled — your deadline may have passed "
            "or there are no topics to study yet._"
        )

    horizon = max(s.session_date for s in plan.sessions)
    days_left = (horizon - reference).days

    header_extra = ""
    if session is not None and session.framework:
        header_extra = f" for **{session.framework}**"

    lines: list[str] = [
        f"📅 **Your study plan{header_extra} — {days_left} day(s) to horizon**",
        "",
        "| Date | Topic | Activity | Duration |",
        "|------|-------|----------|----------|",
    ]
    for s in plan.sessions:
        icon = _ACTIVITY_ICONS.get(s.activity_type, s.activity_type.value)
        lines.append(
            f"| {s.session_date.isoformat()} "
            f"| {s.topic} "
            f"| {icon} "
            f"| {s.estimated_duration_min} min |"
        )

    if plan.weak_areas_prioritised:
        lines.append("")
        lines.append(
            "**Prioritised weak areas:** "
            + ", ".join(plan.weak_areas_prioritised)
        )

    return "\n".join(lines)
