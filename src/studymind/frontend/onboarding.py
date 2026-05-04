import chainlit as cl


async def define_framework_and_deadline():
    """Whenever a new chat is created, prompt the user
    for the framework to learn, as well as the deadline."""
    # Step 1: Ask the user for the framework to learn (loop until non-empty)
    framework = ""
    while not framework.strip():
        text_set = await cl.AskUserMessage(
            content="Please enter the framework that you wish to learn:", timeout=60
        ).send()
        framework = text_set["output"] if text_set else ""
        if not framework.strip():
            await cl.Message(content="Framework name cannot be empty. Please try again.").send()

    # Step 2: ask for a dropdown-style choice via action buttons
    choice_set = await cl.AskActionMessage(
        content="Select a dealine option to learn the aforementioned framework.",
        actions=[
            cl.Action(name="cat_a", label="2-3 Days", payload={"value": "days"}),
            cl.Action(name="cat_b", label="A Week", payload={"value": "week"}),
            cl.Action(name="cat_c", label="A Month", payload={"value": "month"}),
            cl.Action(name="cat_d", label="Multiple Months", payload={"value": "months"}),
        ],
        timeout=60,
    ).send()

    deadline = choice_set["payload"]["value"] if choice_set else "none"
    cl.user_session.set("framework", framework)
    cl.user_session.set("deadline", deadline)

    await cl.Message(
        content=f"Great! You'll learn **{framework}** in **{deadline}**.",
        actions=[cl.Action(name="change_framework", label="Change Framework", payload={"value": "change"})]
    ).send()
