"""
Onboarding page — SM-001
Owner: Robin Girardin

Collects framework, deadline, and proficiency level from the user.
"""

# import streamlit as st
# from datetime import date
from studymind.core.session_state import SessionState


def render_onboarding() -> SessionState | None:
    """
    Render the onboarding form and return a SessionState if complete.

    Returns:
        SessionState with framework, deadline, and target_level set,
        or None if the user has not yet submitted the form.
    """
    # TODO(Robin): implement onboarding form
    raise NotImplementedError
