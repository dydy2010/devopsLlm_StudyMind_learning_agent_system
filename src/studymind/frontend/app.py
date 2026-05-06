"""Streamlit chat UI — the only entry point users interact with.

Owns:
    - Session ID lifecycle (URL-stable via st.query_params so refreshes resume
      the same conversation).
        - Loading and saving State to data/sessions/<sid>.json before/after each turn.
    - Calling orchestrator.run() per user message inside an st.status spinner.
    - Surfacing exceptions gracefully so a backend failure does not crash the UI.
"""

import json
import logging
import os
import uuid

import streamlit as st

from studymind.agents.orchestrator import run as orchestrate
from studymind.core.config import SESSIONS_DIR, chroma_client, llm
from studymind.core.state import State, empty_state

logger = logging.getLogger(__name__)


# These factories prevent Streamlit from re-instantiating the long-lived clients
# on every rerun (which happens on every keystroke that updates a widget). The
# underlying singletons live in config.py — these are cached pass-through getters.
@st.cache_resource
def get_llm():
    return llm


@st.cache_resource
def get_chroma():
    return chroma_client


def _session_id() -> str:
    sid = st.query_params.get("sid")
    if not sid:
        sid = uuid.uuid4().hex
        st.query_params["sid"] = sid
    return sid


def _load_state(sid: str) -> State:
    path = SESSIONS_DIR / f"{sid}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            logger.exception("Failed to load session %s — starting fresh", sid)
    return empty_state()


def _save_state(sid: str, state: State) -> None:
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    path = SESSIONS_DIR / f"{sid}.json"
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def main() -> None:
    st.set_page_config(page_title="StudyMind", page_icon="📚")
    st.title("StudyMind")

    # Warm cached clients so any import-time errors surface here, not mid-chat.
    get_llm()
    get_chroma()

    sid = _session_id()
    if "state" not in st.session_state:
        st.session_state["state"] = _load_state(sid)
    state: State = st.session_state["state"]

    for message in state["history"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_input = st.chat_input("What would you like to study?")
    if not user_input:
        return

    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.status("Thinking…", expanded=False):
            try:
                response = orchestrate(user_input, state)
            except Exception as exc:  # noqa: BLE001
                # ChromaDB collection-missing errors land here on the very first
                # generate call if Analyzer has not yet run. Surface a friendly
                # hint rather than crashing the UI.
                # TODO: verify the exact exception in ChromaDB 0.5+ and catch it
                # specifically (chromadb.errors.InvalidCollectionException in
                # some versions, NotFoundError in others).
                logger.exception("Orchestrator failed")
                msg = str(exc).lower()
                if "collection" in msg or "does not exist" in msg:
                    response = (
                        "I don't have that topic indexed yet. "
                        "Tell me what you'd like to study and I'll set it up."
                    )
                else:
                    response = (
                        "Something went wrong on my end. "
                        "Please try again or rephrase the question."
                    )
                state["history"].append({"role": "assistant", "content": response})

        st.markdown(response)

    _save_state(sid, state)


__all__ = ["get_chroma", "get_llm", "main"]


if __name__ == "__main__":
    main()
