import chainlit as cl


@cl.set_starters
async def set_starters():
    return [
        cl.Starter(
            label="Explain PyTorch",
            message="Explain PyTorch for a junior engineer.",
        ),
        cl.Starter(
            label="1-Week React Plan",
            message="Create a 1-week study plan to learn React from scratch.",
        ),
        cl.Starter(
            label="Quiz: Python OOP",
            message="Quiz me on Python object-oriented programming concepts.",
        ),
        cl.Starter(
            label="Project: FastAPI",
            message="Walk me through building a simple REST API with FastAPI.",
        ),
    ]
