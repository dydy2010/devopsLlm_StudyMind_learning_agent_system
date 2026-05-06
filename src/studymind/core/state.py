"""State schema — the single dict shared by every agent in StudyMind.

Every agent receives the same State dict per session and may read from any field.
Only the Orchestrator writes the routing fields (topic, deadline, study_type,
plan_approved) and appends to history. Agents own:
	- Scheduler:         state["plan"]
	- Scheduler/Tracker: state["progress"]

Chunks are NEVER stored in State. They live in ChromaDB collections. State is
serialised to data/sessions/<sid>.json after every turn, so anything we put here is
written to disk — keeping it small and JSON-serialisable matters.
"""

from typing import Literal, TypedDict


class ChatMessage(TypedDict):
    role: Literal["user", "assistant", "system"]
    content: str


class State(TypedDict):
    topic: str                  # set by Orchestrator from "schedule" or "analyze" action
    deadline: str               # ISO date set by Orchestrator from "schedule" action
    study_type: str             # set by Orchestrator after user picks; "" until then
    plan_approved: bool         # flipped to True by Orchestrator on "analyze" action
    plan: dict                  # written by Scheduler — {"week_1": {...}, ...}
    history: list[ChatMessage]  # appended by Orchestrator every turn
    progress: dict              # written by Scheduler/Tracker — completed topics + scores


def empty_state() -> State:
    return State(
        topic="",
        deadline="",
        study_type="",
        plan_approved=False,
        plan={},
        history=[],
        progress={},
    )

