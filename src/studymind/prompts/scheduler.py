"""
Prompts for Scheduler Agent — SM-041
Owner: Dongyuan Gao
"""

SCHEDULER_SYSTEM = "You are an adaptive learning coach. Build a personalised study schedule."

SCHEDULER_USER_TEMPLATE = """\
The user is learning {framework} at {level} level.
Deadline: {deadline}
Topics already covered: {topics_covered}
Weak areas (prioritise these): {weak_areas}

Create a study plan from today until the deadline with daily or bi-daily sessions.
Each session should include a topic, activity type (study / practice_mcq / review / recap),
and estimated duration in minutes.
"""
