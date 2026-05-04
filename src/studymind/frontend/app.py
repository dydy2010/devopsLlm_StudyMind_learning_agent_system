"""Frontend entry point — SM-001.

Main ChainLit application.
"""
import os
import chainlit as cl
from studymind.core.exceptions import UnsupportedProviderError
from studymind.core.llm_client import StudyMindLLMClient
from studymind.core.config import Settings
from studymind.frontend.chat_settings import chat_settings
from studymind.frontend.onboarding import define_framework_and_deadline
from studymind.frontend.provider_models import PROVIDER_MODELS

from __future__ import annotations

from datetime import date
import re

import chainlit as cl

from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.schemas import ProficiencyLevel
from studymind.core.session_state import SessionState

SESSION_STATE_KEY = "session_state"
ORCHESTRATOR_KEY = "orchestrator"


def _get_session_state() -> SessionState:
	state = cl.user_session.get(SESSION_STATE_KEY)
	if state is None:
		state = SessionState()
		cl.user_session.set(SESSION_STATE_KEY, state)
	return state


def _get_orchestrator() -> OrchestratorAgent:
	orchestrator = cl.user_session.get(ORCHESTRATOR_KEY)
	if orchestrator is None:
		orchestrator = OrchestratorAgent()
		cl.user_session.set(ORCHESTRATOR_KEY, orchestrator)
	return orchestrator


def _parse_level(raw: str) -> ProficiencyLevel | None:
	text = raw.strip().lower()
	try:
		return ProficiencyLevel(text)
	except ValueError:
		return None


def _apply_onboarding_message(message: str, session: SessionState) -> str:
	"""Update SessionState from a simple key:value onboarding message."""
	framework_match = re.search(r"(?:framework|topic)\s*[:=]\s*([^,\n]+)", message, re.I)
	level_match = re.search(r"(?:level|proficiency)\s*[:=]\s*([^,\n]+)", message, re.I)
	deadline_match = re.search(r"deadline\s*[:=]\s*(\d{4}-\d{2}-\d{2})", message, re.I)

	updated_fields: list[str] = []

	if framework_match:
		session.framework = framework_match.group(1).strip()
		updated_fields.append(f"framework={session.framework}")

	if level_match:
		level = _parse_level(level_match.group(1))
		if level is not None:
			session.target_level = level
			updated_fields.append(f"level={session.target_level.value}")

	if deadline_match:
		session.deadline = date.fromisoformat(deadline_match.group(1))
		updated_fields.append(f"deadline={session.deadline.isoformat()}")

	if session.is_initialised():
		level_text = session.target_level.value
		return (
			"Onboarding complete. "
			f"Framework: {session.framework}. "
			f"Level: {level_text}. "
			f"Deadline: {session.deadline.isoformat()}.\n\n"
			"You can now ask for an overview, a concept explanation, a mind map, or a schedule."
		)

	if updated_fields:
		return (
			"Saved: "
			+ ", ".join(updated_fields)
			+ "\n\nPlease continue with the missing onboarding fields using this format:\n"
			"framework: pytorch\nlevel: beginner\ndeadline: 2026-06-01"
		)

	return (
		"Before we start, send your onboarding details in this format:\n\n"
		"framework: pytorch\n"
		"level: beginner\n"
		"deadline: 2026-06-01"
	)


def _format_learning_plan(plan) -> str:
	lines = ["Learning plan:"]
	for session in plan.sessions:
		lines.append(
			f"- {session.session_date.isoformat()} | {session.topic} | "
			f"{session.activity_type.value} | {session.estimated_duration_min} min"
		)
	if plan.weak_areas_prioritised:
		lines.append(
			"Weak areas prioritised: " + ", ".join(plan.weak_areas_prioritised)
		)
	return "\n".join(lines)


def _format_response(response) -> str:
	parts = [response.message]

	if response.mindmap is not None:
		parts.append(
			"Mind map:\n```mermaid\n"
			+ response.mindmap.mermaid_source
			+ "\n```"
		)

	if response.concept_card is not None:
		card = response.concept_card
		parts.append(
			f"Concept: {card.concept}\n\n"
			f"{card.description}\n\n"
			"Code example:\n```python\n"
			+ card.code_example
			+ "\n```"
		)
		if card.related_concepts:
			parts.append("Related concepts: " + ", ".join(card.related_concepts))

	if response.learning_plan is not None:
		parts.append(_format_learning_plan(response.learning_plan))

	if response.mcqs:
		parts.append("MCQ output is not rendered yet in the Chainlit frontend.")

	return "\n\n".join(part for part in parts if part)


@cl.on_chat_start
async def on_chat_start() -> None:
	cl.user_session.set(SESSION_STATE_KEY, SessionState())
	cl.user_session.set(ORCHESTRATOR_KEY, OrchestratorAgent())
	await cl.Message(
		content=(
			"StudyMind is ready.\n\n"
			"First, send your onboarding details in this format:\n"
			"framework: pytorch\n"
			"level: beginner\n"
			"deadline: 2026-06-01"
		)
	).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
	text = message.content.strip()
	session = _get_session_state()

	if text.lower() in {"reset", "restart", "reset onboarding"}:
		cl.user_session.set(SESSION_STATE_KEY, SessionState())
		await cl.Message(
			content=(
				"Session reset. Send onboarding again in this format:\n"
				"framework: pytorch\nlevel: beginner\ndeadline: 2026-06-01"
			)
		).send()
		return

	if not session.is_initialised():
		reply = _apply_onboarding_message(text, session)
		await cl.Message(content=reply).send()
		return

	orchestrator = _get_orchestrator()
	response = orchestrator.run(text, session)
	await cl.Message(content=_format_response(response)).send()
