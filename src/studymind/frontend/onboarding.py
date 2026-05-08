from datetime import date

import chainlit as cl


async def define_framework_and_deadline():
    framework = ""
    while not framework.strip():
        text_set = await cl.AskUserMessage(
            content="Please enter the framework that you wish to learn:", timeout=120
        ).send()
        framework = text_set["output"] if text_set else ""
        if not framework.strip():
            await cl.Message(content="Framework name cannot be empty. Please try again.").send()
    cl.user_session.set("framework", framework)  # Store result

    level = ""
    while not level.strip():
        text_set = await cl.AskUserMessage(
            content="Which level of proficiency do you wish to achieve (beginner/intermediate/advanced)?",
            timeout=120,
        ).send()
        level = text_set["output"]
        if level.strip() is None:
            await cl.Message(content="Proficiency level cannot be empty. Please try again.").send()
        if level.strip().lower() not in ["beginner", "intermediate", "advanced"]:
            await cl.Message(content="Please, choose a valid option").send()

    deadline_date: date | None = None
    while deadline_date is None:
        res = await cl.AskUserMessage(
            content="Enter your target deadline (YYYY-MM-DD):",
            timeout=120,
        ).send()
        deadline_str = (res or {}).get("output", "").strip()
        try:
            deadline_date = date.fromisoformat(deadline_str)
            if deadline_date < date.today():
                await cl.Message(content="⚠️ Deadline must be in the future. Try again.").send()
                deadline_date = None
        except ValueError:
            await cl.Message(
                content=f"⚠️ `{deadline_str}` is not a valid YYYY-MM-DD date. Try again."
            ).send()
    cl.user_session.set("deadline", deadline_date.isoformat())  # store result


@cl.action_callback("beginner")
async def on_action_proficiency_beginner(action: cl.Action):
    print(action.payload)


@cl.action_callback("intermediate")
async def on_action_proficiency_intermediate(action: cl.Action):
    print(action.payload)


@cl.action_callback("advanced")
async def on_action_proficiency_advanced(action: cl.Action):
    print(action.payload)


# async def define_framework_and_deadline():
#     """Whenever a new chat is created, prompt the user
#     for the framework to learn, as well as the deadline."""
#     # Step 1: Ask the user for the framework to learn (loop until non-empty)
#     framework = ""
#     while not framework.strip():
#         text_set = await cl.AskUserMessage(
#             content="Please enter the framework that you wish to learn:", timeout=120
#         ).send()
#         framework = text_set["output"] if text_set else ""
#         if not framework.strip():
#             await cl.Message(content="Framework name cannot be empty. Please try again.").send()
#
#     # Step 1b: Proficiency level
#     level_res = await cl.AskActionMessage(
#         content="Select your current proficiency level:",
#         actions=[
#             cl.Action(name="beginner", label="🌱 Beginner", payload={"value": "beginner"}),
#             cl.Action(
#                 name="intermediate",
#                 label="🌿 Intermediate",
#                 payload={"value": "intermediate"},
#             ),
#             cl.Action(name="advanced", label="🌳 Advanced", payload={"value": "advanced"}),
#         ],
#         timeout=120,
#     ).send()
#     payload = (level_res or {}).get("payload", {})
#     level_str = payload.get("value", "beginner") if payload else "beginner"
#     cl.user_session.set("target_level", level_str)
#
#     # Step 2: ask for a dropdown-style choice via action buttons
#     choice_set = await cl.AskActionMessage(
#         content="Select a deadline option to learn the aforementioned framework.",
#         actions=[
#             cl.Action(name="cat_a", label="2-3 Days", payload={"value": "days"}),
#             cl.Action(name="cat_b", label="A Week", payload={"value": "week"}),
#             cl.Action(name="cat_c", label="A Month", payload={"value": "month"}),
#             cl.Action(name="cat_d", label="Multiple Months", payload={"value": "months"}),
#         ],
#         timeout=120,
#     ).send()
#
#     deadline_category = choice_set["payload"]["value"] if choice_set else "none"
#     cl.user_session.set("framework", framework)
#     cl.user_session.set("deadline_category", deadline_category)
#
#     # Step 3: ask for exact deadline date
#     deadline_date: date | None = None
#     while deadline_date is None:
#         res = await cl.AskUserMessage(
#             content="Enter your target deadline (YYYY-MM-DD):",
#             timeout=120,
#         ).send()
#         deadline_str = (res or {}).get("output", "").strip()
#         try:
#             deadline_date = date.fromisoformat(deadline_str)
#             if deadline_date < date.today():
#                 await cl.Message(content="⚠️ Deadline must be in the future. Try again.").send()
#                 deadline_date = None
#         except ValueError:
#             await cl.Message(
#                 content=f"⚠️ `{deadline_str}` is not a valid YYYY-MM-DD date. Try again."
#             ).send()
#     cl.user_session.set("deadline", deadline_date.isoformat())
#
#     # Construct real SessionState
#     state = SessionState(
#         framework=cl.user_session.get("framework", ""),
#         target_level=ProficiencyLevel(cl.user_session.get("target_level", "beginner")),
#         deadline=date.fromisoformat(cl.user_session.get("deadline")),
#     )
#     cl.user_session.set("session_state", state)
#
#     await cl.Message(
#         content=(
#             f"Great! You'll learn **{framework}** by **{deadline_date.isoformat()}**.\n\n"
#             f"• Framework: {state.framework}\n"
#             f"• Level: {state.target_level.value}\n"
#             f"• Deadline: {state.deadline.isoformat()}\n\n"
#             "You can now ask me for:\n"
#             "• 'Give me an overview'\n"
#             "• 'Generate a mind map'\n"
#             "• 'Explain nn.Module'\n"
#             "• 'Schedule my learning'\n"
#             "• 'Check my progress'\n"
#             "• 'Quiz me'\n\n"
#             'Type **"reset"** at any time to restart onboarding.'
#         ),
#     ).send()
