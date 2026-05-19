"""
Orchestrator Agent — SM-030, SM-031
Owner: Dongyuan Gao

Routes user messages to the appropriate agent and assembles the final
OrchestratorResponse for the frontend.

For scheduler and progress intents, the response message is a self-contained
markdown block (table / progress bar) so the frontend can render it directly
regardless of whether it streams through an LLM or not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from studymind.core import progress as progress_tracker
from studymind.core.config import settings
from studymind.core.exam_parser import (
    REGISTER_FORMAT_HINT,
    REMOVE_FORMAT_HINT,
    parse_register_exam,
    parse_remove_exam,
)
from studymind.core.schemas import OrchestratorResponse, UserIntent
from studymind.core.session_state import SessionState
from studymind.prompts.orchestrator import (
    CONVERSATIONAL_FALLBACK_SYSTEM,
    ORCHESTRATOR_SYSTEM,
)

from .analyzer import AnalyzerAgent
from .base import BaseAgent
from .generator import GeneratorAgent
from .scheduler import SchedulerAgent, format_plan_as_markdown

if TYPE_CHECKING:
    from studymind.core.llm_client import StudyMindLLMClient


# Intents whose response.message can be very long (multi-row markdown tables,
# progress bars, or large JSON payloads). For these we store a short placeholder
# in conversation history so the LLM doesn't re-read kilobytes of stale
# artefacts every turn. The full content remains in response for the caller.
_ARTIFACT_INTENTS: set[UserIntent] = {
    UserIntent.SCHEDULE_SESSION,
    UserIntent.CHECK_PROGRESS,
    UserIntent.LIST_EXAMS,
    UserIntent.PRACTICE_MCQ,
}

_UNKNOWN_FALLBACK_MESSAGE = (
    "I could not classify that request yet. "
    "Try: overview, mindmap, explain concept, progress, or schedule."
)


def _history_message(response: OrchestratorResponse) -> str:
    """Compact summary of `response.message` for chat-history storage.

    For artefact intents we synthesise a one-line placeholder from the
    structured payload (LearningPlan / ProgressReport / exam count). This
    keeps `session.conversation_history` small when it is later sent back
    to the LLM as context.
    """
    if response.intent not in _ARTIFACT_INTENTS:
        return response.message

    if response.intent == UserIntent.SCHEDULE_SESSION:
        n = len(response.learning_plan.sessions) if response.learning_plan else 0
        return f"📅 Generated a learning plan with {n} session(s)."

    if response.intent == UserIntent.CHECK_PROGRESS:
        r = response.progress_report
        if r is not None:
            return (
                f"📊 Progress: {r.completion_percentage:.0f}% complete, "
                f"streak {r.study_streak} day(s), "
                f"{len(r.weak_areas)} weak area(s)."
            )
        return "📊 Progress report generated."

    # LIST_EXAMS: keep the headline only.
    first_line = response.message.split("\n", 1)[0]
    return first_line


class OrchestratorAgent(BaseAgent):
    """Classifies user intent and delegates to specialised agents.

    Flowchart:
        user message
            |
            v
        classify_intent()
            |
            v
        session.is_ready_for_intent(intent)?
            |
        +---+-----------------------------+
        | yes                             | no
        v                                 v
        route by intent               onboarding reminder
        |                                 |
        +-> GET_OVERVIEW ---------> Analyzer(session, intent=GET_OVERVIEW)
        |
        +-> GENERATE_MINDMAP -----> Analyzer(session, intent=GENERATE_MINDMAP)
        |                           └ if not is_in_scope: return analyzer.summary
        |                           └ else: Generator.generate_mindmap
        |
        +-> EXPLAIN_CONCEPT ------> Analyzer(session, intent=EXPLAIN_CONCEPT)
        |                           └ if not is_in_scope: return analyzer.summary
        |                           └ else: Generator.generate_concept_card
        |
        +-> SCHEDULE_SESSION -----> Scheduler -> markdown table
        |
        +-> CHECK_PROGRESS -------> ProgressTracker -> markdown report
        |
        +-> REGISTER_EXAM --------> exam_parser -> session.add_exam
        |
        +-> LIST_EXAMS -----------> session.list_exams -> markdown table
        |
        +-> REMOVE_EXAM ----------> exam_parser -> session.remove_exam
        |
        +-> PRACTICE_MCQ ---------> placeholder for now
        |
        +-> UNKNOWN --------------> fallback message
            |
            v
        save conversation turn (compact summary for artefact intents)
            |
            v
        return OrchestratorResponse
    """

    def __init__(
        self,
        analyzer: AnalyzerAgent | None = None,
        generator: GeneratorAgent | None = None,
        scheduler: SchedulerAgent | None = None,
        llm_client: StudyMindLLMClient | None = None,
    ) -> None:
        # Dependency injection keeps this class easy to unit test.
        self.analyzer = analyzer or AnalyzerAgent()
        self.generator = generator or GeneratorAgent()
        # If an LLM client is provided and no scheduler was injected, build a
        # scheduler that can use it for optional polish (LLM enhancement is
        # opt-in via SchedulerConfig.enable_llm_enhanced).
        self.scheduler = scheduler or SchedulerAgent(llm_client=llm_client)
        self.llm_client = llm_client
        self._intent_cache: dict[str, UserIntent] = {}
        self._fallback_cache: dict[str, str] = {}

    def classify_intent(self, user_message: str) -> UserIntent:
        """Classify user intent with a fast keyword path and an LLM fallback.

        Keywords cover the common 95 % of inputs instantly with zero API cost.
        Ambiguous messages that keywords cannot resolve trigger a lightweight
        LLM call (one non-streaming round-trip). Results are cached so
        ``route.py`` calling ``classify_intent()`` twice only pays once.
        """
        cache_key = user_message.strip().lower()

        # Cache hit: avoid double LLM calls when route.py calls us twice.
        if cache_key in self._intent_cache:
            return self._intent_cache[cache_key]

        # Fast path: keyword matching (unchanged logic).
        intent = self._keyword_classify(cache_key)
        if intent != UserIntent.UNKNOWN:
            self._intent_cache[cache_key] = intent
            return intent

        # LLM fallback only for genuinely ambiguous messages.
        if self.llm_client and settings.orchestrator_llm_fallback:
            # TODO: Pass temperature=0 for deterministic classification once
            #       StudyMindLLMClient.chat() exposes it.
            intent = self._llm_classify(user_message)
            self._intent_cache[cache_key] = intent
            # Soft cap to prevent unbounded growth in very long sessions.
            if len(self._intent_cache) > 256:
                self._intent_cache.clear()
            return intent

        self._intent_cache[cache_key] = UserIntent.UNKNOWN
        return UserIntent.UNKNOWN

    def _keyword_classify(self, text: str) -> UserIntent:
        """Deterministic keyword-based intent classification."""
        if not text:
            return UserIntent.UNKNOWN

        # Exam-registry intents are checked first so they win over the
        # broader "schedule" keyword in messages like
        # "register exam ... and schedule".
        if any(k.lower() in text for k in ["register exam", "add exam", "new exam", "create exam", "sign up for exam"]):
            return UserIntent.REGISTER_EXAM
        if any(k.lower() in text for k in ["remove exam", "delete exam", "drop exam", "cancel exam"]):
            return UserIntent.REMOVE_EXAM
        if any(k.lower() in text for k in ["list exams", "show exams", "my exams", "show my exams", "what exams", "all exams", "exams i have", "my exam list"]):
            return UserIntent.LIST_EXAMS

        if any(
            k.lower() in text
            for k in [
                "mindmap",
                "mind map",
                "mermaid",
                "visual map",
                "diagram",
                "tree",
                "structure of",
                "chart",
                "flowchart",
            ]
        ):
            return UserIntent.GENERATE_MINDMAP
        if any(
            k.lower() in text
            for k in [
                "mcq",
                "quiz",
                "practice question",
                "test me",
                "exercise",
                "practice",
                "drill",
                "exam question",
                "assessment",
            ]
        ):
            return UserIntent.PRACTICE_MCQ
        if any(
            k.lower() in text
            for k in [
                "explain",
                "what is",
                "how does",
                "concept",
                "concept card",
                "define",
                "describe",
                "tell me about",
                "learn about",
                "teach me",
                "tutorial on",
                "basics of",
                "fundamentals of",
            ]
        ):
            return UserIntent.EXPLAIN_CONCEPT
        if any(
            k.lower() in text
            for k in [
                "progress",
                "weak area",
                "how am i doing",
                "my progress",
                "where am i",
                "status",
                "stats",
                "how far",
                "completion",
                "coverage",
            ]
        ):
            return UserIntent.CHECK_PROGRESS
        if any(
            k.lower() in text
            for k in [
                "schedule",
                "plan",
                "deadline",
                "next session",
                "study plan",
                "timeline",
                "calendar",
                "study routine",
                "learning path",
                "learning journey",
                "study journey",
                "roadmap",
                "organize my study",
            ]
        ):
            return UserIntent.SCHEDULE_SESSION
        if any(
            k.lower() in text
            for k in [
                "overview",
                "summary",
                "big picture",
                "summarize",
                "tl;dr",
                "high level",
                "general idea",
                "brief",
                "walkthrough",
            ]
        ):
            return UserIntent.GET_OVERVIEW
        return UserIntent.UNKNOWN

    def _llm_classify(self, user_message: str) -> UserIntent:
        """Call the LLM to classify an ambiguous message."""
        messages = [
            {"role": "system", "content": ORCHESTRATOR_SYSTEM},
            {"role": "user", "content": f"User message: {user_message}"},
        ]
        try:
            response_text = "".join(self.llm_client.chat(messages, stream=False))
            cleaned = response_text.strip().lower()
            return UserIntent(cleaned)
        except Exception:
            return UserIntent.UNKNOWN

    def _conversational_fallback(
        self, user_message: str, session: SessionState
    ) -> str:
        """Call the LLM to answer unclassifiable messages naturally.

        For an unclassifiable message, ``classify_intent()`` may already have
        paid for one LLM call (the ``_llm_classify`` path). Then ``run()``
        pays for a second LLM call here. Both results are cached, so warm
        paths are free.
        """
        cache_key = user_message.strip().lower()
        if cache_key in self._fallback_cache:
            return self._fallback_cache[cache_key]

        messages = [
            {"role": "system", "content": CONVERSATIONAL_FALLBACK_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"User message: {user_message}\n"
                    f"Learner framework: "
                    f"{session.framework or 'not yet chosen'}"
                ),
            },
        ]
        try:
            response_text = "".join(
                self.llm_client.chat(messages, stream=False)
            ).strip()
            if not response_text:
                return _UNKNOWN_FALLBACK_MESSAGE
            response_text = response_text[:500]
            self._fallback_cache[cache_key] = response_text
            if len(self._fallback_cache) > 64:
                self._fallback_cache.clear()
            return response_text
        except Exception:
            return _UNKNOWN_FALLBACK_MESSAGE

    def run(self, user_message: str, session: SessionState) -> OrchestratorResponse:
        """
        Classify intent and route to the correct agent pipeline.

        Args:
            user_message: Raw text from the user.
            session: Current SessionState (framework, deadline, progress, etc.).

        Returns:
            OrchestratorResponse with the reply and any artefacts (mindmap, etc.).
        """
        # Step 1: classify the request into one stable intent value.
        intent = self.classify_intent(user_message)
        message = ""
        response = OrchestratorResponse(intent=intent, message="")

        # Step 2: block actions that need onboarding/progress data first.
        if not session.is_ready_for_intent(intent):
            message = (
                "Please complete onboarding first: choose a framework and deadline, "
                "then I can schedule, generate artefacts, and track progress."
            )
            response = OrchestratorResponse(intent=UserIntent.UNKNOWN, message=message)
            session.add_conversation_turn(user_message, message, response.intent)
            return response

        try:
            # Step 3: route to the matching pipeline and assemble exactly one
            # primary payload field on the response.
            #
            # The Analyzer needs `session` (for framework, level, history,
            # weak-areas) and the resolved `intent` (to pick the right summary
            # template). When the user query is off-topic, `is_in_scope=False`
            # and we short-circuit before invoking the Generator — there is
            # nothing useful to build a mind map / concept card from.
            if intent == UserIntent.GET_OVERVIEW:
                analysed = self.analyzer.run(user_message, session, intent=UserIntent.GET_OVERVIEW)
                if analysed.is_in_scope:
                    session.update_topics_covered(analysed.topic)
                message = analysed.summary
                response = OrchestratorResponse(intent=intent, message=message)

            elif intent == UserIntent.GENERATE_MINDMAP:
                analysed = self.analyzer.run(
                    user_message, session, intent=UserIntent.GENERATE_MINDMAP
                )
                if not analysed.is_in_scope:
                    response = OrchestratorResponse(intent=intent, message=analysed.summary)
                else:
                    session.update_topics_covered(analysed.topic)
                    mindmap = self.generator.generate_mindmap(analysed)
                    message = f"Generated a mind map for {mindmap.topic}."
                    response = OrchestratorResponse(intent=intent, message=message, mindmap=mindmap)

            elif intent == UserIntent.EXPLAIN_CONCEPT:
                analysed = self.analyzer.run(
                    user_message, session, intent=UserIntent.EXPLAIN_CONCEPT
                )
                if not analysed.is_in_scope:
                    response = OrchestratorResponse(intent=intent, message=analysed.summary)
                else:
                    session.update_topics_covered(analysed.topic)
                    card = self.generator.generate_concept_card(user_message, analysed)
                    message = f"Prepared a concept card for {card.concept}."
                    response = OrchestratorResponse(
                        intent=intent, message=message, concept_card=card
                    )

            elif intent == UserIntent.SCHEDULE_SESSION:
                plan = self.scheduler.run(session)
                # Self-contained markdown so the frontend can render directly.
                message = format_plan_as_markdown(plan, session)
                response = OrchestratorResponse(intent=intent, message=message, learning_plan=plan)

            elif intent == UserIntent.CHECK_PROGRESS:
                report = progress_tracker.build_report(session)
                message = progress_tracker.format_report_as_markdown(report, session)
                response = OrchestratorResponse(
                    intent=intent, message=message, progress_report=report
                )

            elif intent == UserIntent.REGISTER_EXAM:
                exam = parse_register_exam(user_message)
                if exam is None:
                    message = REGISTER_FORMAT_HINT
                elif exam.days_until() < 0:
                    message = (
                        f"⚠️ The date {exam.exam_date.isoformat()} is in the past. "
                        "Please register an exam with a future date."
                    )
                else:
                    session.add_exam(exam)
                    topic_str = f" ({len(exam.topics)} topic(s))" if exam.topics else ""
                    message = (
                        f"✅ Registered exam **{exam.subject}** on "
                        f"{exam.exam_date.isoformat()}{topic_str}."
                    )
                response = OrchestratorResponse(intent=intent, message=message)

            elif intent == UserIntent.LIST_EXAMS:
                exams = session.list_exams()
                if not exams:
                    message = "No exams registered yet. Use `register exam: ...` to add one."
                else:
                    rows = [
                        "| Subject | Date | Days | Topics |",
                        "|---------|------|------|--------|",
                    ]
                    for e in exams:
                        topics_cell = ", ".join(e.topics) if e.topics else "—"
                        rows.append(
                            f"| {e.subject} | {e.exam_date.isoformat()} "
                            f"| {e.days_until()} | {topics_cell} |"
                        )
                    message = "📆 **Your registered exams**\n\n" + "\n".join(rows)
                response = OrchestratorResponse(intent=intent, message=message)

            elif intent == UserIntent.REMOVE_EXAM:
                subject = parse_remove_exam(user_message)
                if subject is None:
                    message = REMOVE_FORMAT_HINT
                elif session.remove_exam(subject):
                    message = f"✅ Removed exam **{subject}**."
                else:
                    message = (
                        f"No exam found for subject **{subject}**. "
                        "Use `list exams` to see what's registered."
                    )
                response = OrchestratorResponse(intent=intent, message=message)

            elif intent == UserIntent.PRACTICE_MCQ:
                # Use GET_OVERVIEW intent so the analyzer returns a well-formed
                # paragraph suitable as context for MCQ generation. This avoids
                # adding PRACTICE_MCQ to the narrow AnalyzerIntent alias.
                analysed = self.analyzer.run(user_message, session, intent=UserIntent.GET_OVERVIEW)
                if not analysed.is_in_scope:
                    response = OrchestratorResponse(intent=intent, message=analysed.summary)
                else:
                    session.update_topics_covered(analysed.topic)
                    mcqs = self.generator.generate_mcqs(analysed, session)
                    message = f"Generated {len(mcqs)} practice questions for {analysed.topic}."
                    response = OrchestratorResponse(intent=intent, message=message, mcqs=mcqs)

            else:
                if self.llm_client and settings.orchestrator_llm_fallback:
                    message = self._conversational_fallback(
                        user_message, session
                    )
                else:
                    message = _UNKNOWN_FALLBACK_MESSAGE
                response = OrchestratorResponse(
                    intent=UserIntent.UNKNOWN, message=message
                )

        except NotImplementedError:
            # Some downstream agents are still stubs; fail clearly rather than crash.
            message = "That pipeline is still under development in this branch."
            response = OrchestratorResponse(intent=intent, message=message)

        # Step 4: always save the turn so later requests have short chat memory.
        # We store a compact summary for artefact intents (plans, reports, exam
        # tables) so the LLM context stays small; the full markdown is still
        # available to the caller via `response.message`.
        session.add_conversation_turn(user_message, _history_message(response), response.intent)
        return response
