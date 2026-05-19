from datetime import date

import chainlit as cl

from studymind.core.session_state import SessionState


async def ask_until_valid(prompt: str, validate_fn=None, timeout: int = 120) -> str:
    """
    validate_fn(value: str) -> str | None
        None  → valid
        str   → invalid, returned string is shown as the error message
    """
    while True:
        res = await cl.AskUserMessage(content=prompt, timeout=timeout, author="StudyMind AI").send()
        value = (res or {}).get("output", "").strip()

        if not value:
            await cl.Message(
                content="⚠️ This field cannot be empty. Please try again.",
                author="StudyMind AI"
            ).send()
            continue

        if validate_fn:
            error = validate_fn(value)
            if error:
                await cl.Message(content=error, author="StudyMind AI").send()
                continue

        return value


# MVP supports only PyTorch — the RAG store is populated from PyTorch docs and
# the topic catalog is hardcoded to PyTorch. Other frameworks would silently
# return PyTorch content via fallback, which confuses the user.
_SUPPORTED_FRAMEWORKS: set[str] = {"pytorch"}


def framework_validator(value: str) -> str | None:
    """Reject any framework other than PyTorch in the current MVP."""
    if value.strip().lower() in _SUPPORTED_FRAMEWORKS:
        return None
    return (
        f"⚠️ `{value}` is not supported yet. "
        "The current MVP only covers **PyTorch**. "
        "Please type `pytorch` to continue."
    )


def proficiency_validator(value: str) -> str | None:
    "A helper that validate the user provider proficiency level"
    error_msg = (
        f"⚠️ `{value}` is not valid."
        "Choose `beginner`, `intermediate`, or `advanced`."
    )
    return (
        None
        if value.strip().lower() in ["beginner", "intermediate", "advanced"]
        else error_msg
    )


def date_validator(value: str):
    "A helper that validate the user provider date"
    try:
        d = date.fromisoformat(value.strip())
    except ValueError:
        return (
            f"⚠️ `{value}` is not a valid date."
            "Please use `YYYY-MM-DD` format."
        )
    if d < date.today():
        return "⚠️ Deadline must be in the future."
    return None

async def onboarding(session: SessionState):
    """Prompt the user for the framework to learn,
    the learning proficiency and deadline.
    Add the given parameters to the app system prompt."""

    cl.user_session.set("onboarded", True)

    framework = await ask_until_valid(
        prompt="Which framework do you wish to learn? (currently supported: `pytorch`)",
        validate_fn=framework_validator,
    )
    # Normalise to the canonical lowercase form used by the topic catalog and RAG store.
    framework = framework.strip().lower()
    cl.user_session.set("framework", framework)

    level = await ask_until_valid(
        prompt="Which proficiency level? (beginner/intermediate/advanced)",
        validate_fn=proficiency_validator
    )
    cl.user_session.set("level", level)

    deadline_str = await ask_until_valid(
        prompt="What is your target deadline? (`YYYY-MM-DD`)",
        validate_fn=date_validator,
    )
    cl.user_session.set("deadline", deadline_str)

    session.framework = framework
    session.deadline = date.fromisoformat(deadline_str)
    session.target_level = level
    session.add_system_prompt()  # Add to conversation history
    await cl.Message(
        content=(
            f"All set! You're learning **{framework}**"
            f" up to **{level}** level"
            f" by **{deadline_str}**. "
            "Ask me anything."
        ),
        author="StudyMind AI"
    ).send()
