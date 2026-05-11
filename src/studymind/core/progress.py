"""
Progress Tracker — SM-040
Owner: Dongyuan Gao

Builds a ProgressReport snapshot from SessionState. Pure data — no LLM
dependency in the default path. The orchestrator calls `build_report()`
when the user asks "how am I doing?" and renders the result with
`format_report_as_markdown()`.

Design notes:
  * Strong area = topic with score >= 80% AND attempts >= 2 (symmetric with
    `TopicPerformance.is_weak` which requires attempts >= 2). One lucky guess
    does not promote a topic to "strong".
  * Streak = consecutive days of activity ending today OR yesterday. The
    one-day grace period prevents a "broken streak" panic when the user
    hasn't studied yet today — the streak is only lost after two consecutive
    silent days.
  * Recommendation is template-based; the orchestrator can optionally pass an
    LLM client to polish the message (Step 3b style).
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from studymind.core.schemas import ExamEntry, ProgressReport
from studymind.core.session_state import SessionState
from studymind.core.topic_catalog import get_framework_topics

logger = logging.getLogger(__name__)

# Width of the markdown progress bar in block characters.
_BAR_WIDTH: int = 20

# Score thresholds used by progress analytics.
_STRONG_SCORE_THRESHOLD: float = 0.8
_MIN_ATTEMPTS_FOR_CLASSIFICATION: int = 2


def build_report(session: SessionState, today: date | None = None) -> ProgressReport:
    """Construct a ProgressReport from the current session state.

    All data comes purely from SessionState — no LLM, no network calls.
    The full data flow is:

        session.topics_covered + get_framework_topics()
            → completion_pct    (division)
        session.performance (score < 0.6, attempts >= 2)
            → weak_areas        (list filter)
        session.performance (score >= 0.8, attempts >= 2)
            → strong_areas      (list filter)
        session.activity_dates
            → streak            (consecutive-day count)
        session.deadline
            → days_until_deadline (date subtraction)
        session.exam_registry
            → next_exam         (min by date)
        all of the above
            → recommendation    (if/elif template, no generation)

    Args:
        session: The user's SessionState.
        today: Optional override for "today" — useful in tests.

    Returns:
        ProgressReport with all derived fields populated.
    """
    reference = today or date.today()
    all_topics = get_framework_topics(session.framework or "pytorch")
    total = len(all_topics)
    covered = len(session.topics_covered)
    completion_pct = (covered / total * 100) if total > 0 else 0.0

    weak_areas = session.get_weak_areas()
    strong_areas = _strong_areas(session)
    streak = _compute_streak(session.activity_dates, reference)

    days_until_deadline = None
    if session.deadline is not None:
        days_until_deadline = (session.deadline - reference).days

    next_exam = session.get_next_exam(reference)
    recommendation = _build_recommendation(
        session=session,
        weak_areas=weak_areas,
        streak=streak,
        next_exam=next_exam,
        completion_pct=completion_pct,
        today=reference,
    )

    return ProgressReport(
        total_topics=total,
        topics_covered=covered,
        completion_percentage=round(completion_pct, 1),
        weak_areas=weak_areas,
        strong_areas=strong_areas,
        study_streak=streak,
        days_until_deadline=days_until_deadline,
        next_exam=next_exam,
        recommendation=recommendation,
    )


# ── derivations ──────────────────────────────────────────────────────────────


def _strong_areas(session: SessionState) -> list[str]:
    """Topics with sustained high performance (>=80% over >=2 attempts)."""
    return [
        topic
        for topic, perf in session.performance.items()
        if perf.attempts >= _MIN_ATTEMPTS_FOR_CLASSIFICATION
        and perf.score >= _STRONG_SCORE_THRESHOLD
    ]


def _compute_streak(activity_dates: list[date], today: date) -> int:
    """Consecutive days of activity ending today (with one-day grace).

    Walk backward from today; if today has no recorded activity, start from
    yesterday so the user has a grace window to keep their streak alive.
    """
    if not activity_dates:
        return 0
    activity_set = set(activity_dates)
    cursor = today if today in activity_set else today - timedelta(days=1)
    streak = 0
    while cursor in activity_set:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _build_recommendation(
    *,
    session: SessionState,
    weak_areas: list[str],
    streak: int,
    next_exam: ExamEntry | None,
    completion_pct: float,
    today: date,
) -> str:
    """Pick the most actionable next step. Template-based, no LLM."""
    if not session.is_initialised():
        return "Complete onboarding first — pick a framework and a deadline."

    # Imminent exam takes priority over weak-area focus.
    if next_exam is not None and 0 <= next_exam.days_until(today) <= 7:
        return (
            f"Your **{next_exam.subject}** exam is in {next_exam.days_until(today)} "
            f"day(s). Recap your registered topics today."
        )

    if weak_areas:
        weakest = weak_areas[0]
        return f"Focus on **{weakest}** — your weakest area. Practice it today."

    if not session.topics_covered:
        return (
            f"Welcome! Start with an overview of {session.framework} "
            "or ask for a mind map."
        )

    if streak == 0:
        return "You haven't studied today yet — pick any topic to keep your streak alive."

    if streak >= 3:
        return (
            f"Strong {streak}-day streak! Keep going — try a new topic or review one "
            "you've covered."
        )

    return (
        f"You've covered {len(session.topics_covered)} topic(s) "
        f"({completion_pct:.0f}% of the framework). Pick the next one when you're ready."
    )


# ── markdown rendering (consumed by Orchestrator) ────────────────────────────


def format_report_as_markdown(
    report: ProgressReport,
    session: SessionState | None = None,
) -> str:
    """Render a ProgressReport as a self-contained markdown block.

    Same rationale as `agents.scheduler.format_plan_as_markdown`: keeps the
    output renderer-agnostic so any markdown surface (current main, Robin's
    branch, GitHub preview) can display it directly.
    """
    framework_label = (
        f" for **{session.framework}**" if session and session.framework else ""
    )
    bar = _progress_bar(report.completion_percentage)

    lines: list[str] = [
        f"📊 **Your progress{framework_label}**",
        "",
        "```",
        f"Completion:  {bar}  {report.completion_percentage:.0f}% "
        f"({report.topics_covered}/{report.total_topics} topics)",
        f"Streak:      🔥 {report.study_streak} day(s)",
    ]
    if report.days_until_deadline is not None:
        lines.append(f"Deadline:    {report.days_until_deadline} day(s) remaining")
    if report.next_exam is not None:
        lines.append(
            f"Next exam:   {report.next_exam.subject} "
            f"in {report.next_exam.days_until()} day(s)"
        )
    lines.append("```")
    lines.append("")

    # Strong / weak side-by-side table.
    if report.strong_areas or report.weak_areas:
        rows = max(len(report.strong_areas), len(report.weak_areas))
        lines.append("| Strong areas ✅ | Weak areas ⚠️ |")
        lines.append("|----------------|---------------|")
        for i in range(rows):
            left = report.strong_areas[i] if i < len(report.strong_areas) else ""
            right = report.weak_areas[i] if i < len(report.weak_areas) else ""
            lines.append(f"| {left} | {right} |")
        lines.append("")

    if report.recommendation:
        lines.append(f"💡 *{report.recommendation}*")

    return "\n".join(lines)


def _progress_bar(pct: float) -> str:
    """Render a fixed-width unicode bar (█ filled, ░ empty)."""
    pct_clamped = max(0.0, min(100.0, pct))
    filled = round(pct_clamped / 100 * _BAR_WIDTH)
    return "█" * filled + "░" * (_BAR_WIDTH - filled)


__all__ = ["build_report", "format_report_as_markdown"]
