#!/usr/bin/env python3
"""
Generate StudyMind PowerPoint presentation (.pptx)
Light background, dark text, minimalistic but engaging.
"""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

# ── Configuration ──────────────────────────────────────────────────────────
SLIDE_WIDTH = Inches(13.333)   # 16:9
SLIDE_HEIGHT = Inches(7.5)

# Colors (light theme)
BG_COLOR = RGBColor(0xFF, 0xFF, 0xFF)       # White
BG_ALT = RGBColor(0xF7, 0xF9, 0xFC)         # Very light blue-grey
TITLE_COLOR = RGBColor(0x1A, 0x20, 0x2C)    # Dark slate
TEXT_COLOR = RGBColor(0x37, 0x41, 0x51)     # Medium dark grey
ACCENT_BLUE = RGBColor(0x3B, 0x82, 0xF6)    # Blue (Dongyuan)
ACCENT_GREEN = RGBColor(0x10, 0xB9, 0x81)   # Green (Andrin)
ACCENT_ORANGE = RGBColor(0xF9, 0x73, 0x16)  # Orange (Robin)
ACCENT_PURPLE = RGBColor(0x8B, 0x5C, 0xF6)  # Purple (Semrawit)
ACCENT_RED = RGBColor(0xEF, 0x44, 0x44)     # Red (for emphasis)
LIGHT_GREY = RGBColor(0xE2, 0xE8, 0xF0)     # Light grey for boxes

# Font sizes
TITLE_SIZE = Pt(36)
SUBTITLE_SIZE = Pt(18)
HEADING_SIZE = Pt(28)
BODY_SIZE = Pt(16)
SMALL_SIZE = Pt(14)


def set_slide_bg(slide, color=BG_COLOR):
    """Set solid background color for a slide."""
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_text_box(slide, left, top, width, height, text, font_size=BODY_SIZE,
                 font_color=TEXT_COLOR, bold=False, align=PP_ALIGN.LEFT,
                 font_name="Calibri"):
    """Add a text box with consistent formatting."""
    shape = slide.shapes.add_textbox(left, top, width, height)
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = font_size
    p.font.color.rgb = font_color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = align
    return shape


def add_rounded_rect(slide, left, top, width, height, fill_color, line_color=None):
    """Add a rounded rectangle shape."""
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if line_color:
        shape.line.color.rgb = line_color
        shape.line.width = Pt(1.5)
    else:
        shape.line.fill.background()
    return shape


def add_notes(slide, text):
    """Add speaker notes to a slide."""
    notes_slide = slide.notes_slide
    notes_tf = notes_slide.notes_text_frame
    notes_tf.text = text


def create_presentation():
    prs = Presentation()
    prs.slide_width = SLIDE_WIDTH
    prs.slide_height = SLIDE_HEIGHT

    # Use blank layout for all slides
    blank_layout = prs.slide_layouts[6]  # Blank

    # ── Slide 1: Title + Team ────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    # Title (moved up for better visual balance)
    add_text_box(slide, Inches(1), Inches(1.5), Inches(11.333), Inches(1),
                 "StudyMind", TITLE_SIZE, TITLE_COLOR, True, PP_ALIGN.CENTER)
    add_text_box(slide, Inches(1), Inches(2.4), Inches(11.333), Inches(0.6),
                 "A Multi-Agent AI Learning Assistant", SUBTITLE_SIZE, TEXT_COLOR, False, PP_ALIGN.CENTER)

    # Subtitle line
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(4.5), Inches(3.1), Inches(4.333), Pt(2))
    line.fill.solid()
    line.fill.fore_color.rgb = ACCENT_BLUE
    line.line.fill.background()

    # Team section
    add_text_box(slide, Inches(1), Inches(3.5), Inches(11.333), Inches(0.5),
                 "HSLU DevOps & LLMs  |  May 2026", SMALL_SIZE, TEXT_COLOR, False, PP_ALIGN.CENTER)

    # Team members with color-coded labels
    team_data = [
        ("Semrawit", "Framing, Motivation, Closing", ACCENT_PURPLE),
        ("Dongyuan", "Orchestrator, Scheduler, Architecture", ACCENT_BLUE),
        ("Andrin", "Analyzer + RAG Pipeline", ACCENT_GREEN),
        ("Robin", "Generator + Live Demos", ACCENT_ORANGE),
    ]
    y_start = Inches(4.6)
    for i, (name, role, color) in enumerate(team_data):
        x = Inches(1.5 + i * 2.8)
        # Color bar
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y_start, Inches(2.3), Pt(4))
        bar.fill.solid()
        bar.fill.fore_color.rgb = color
        bar.line.fill.background()
        add_text_box(slide, x, y_start + Inches(0.15), Inches(2.3), Inches(0.3),
                     name, Pt(15), TITLE_COLOR, True, PP_ALIGN.CENTER)
        add_text_box(slide, x, y_start + Inches(0.45), Inches(2.3), Inches(0.7),
                     role, SMALL_SIZE, TEXT_COLOR, False, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Semrawit | 0:00–0:30\n"
        "Welcome the audience. State the project name and team.\n"
        "Hook: 'We built an AI study companion in one semester — here's how.'\n"
        "Transition: 'First, let me frame the problem we set out to solve.'")

    # ── Slide 2: Motivation ────────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.8),
                 "The Problem", HEADING_SIZE, TITLE_COLOR, True)

    # Accent line
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.2), Inches(1.5), Pt(3))
    line.fill.solid()
    line.fill.fore_color.rgb = ACCENT_RED
    line.line.fill.background()

    problems = [
        "Passive studying — re-reading and highlighting leads to low retention",
        "Fragmented materials — lecture notes, docs, and past exams are unintegrated",
        "No real-time feedback — students do not know their weak areas",
    ]
    y = Inches(1.6)
    for i, problem in enumerate(problems):
        # Number circle
        circle = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.9), y, Inches(0.4), Inches(0.4))
        circle.fill.solid()
        circle.fill.fore_color.rgb = ACCENT_RED
        circle.line.fill.background()
        add_text_box(slide, Inches(0.9), y + Inches(0.05), Inches(0.4), Inches(0.3),
                     str(i + 1), Pt(14), BG_COLOR, True, PP_ALIGN.CENTER)

        # Problem text
        add_text_box(slide, Inches(1.5), y + Inches(0.05), Inches(10), Inches(0.5),
                     problem, BODY_SIZE, TEXT_COLOR)
        y += Inches(0.9)

    # Citation
    add_text_box(slide, Inches(0.8), Inches(4.5), Inches(11.7), Inches(0.4),
                 "Dunlosky et al., 2013 — 'Improving Students' Learning With Effective Learning Techniques'",
                 SMALL_SIZE, RGBColor(0x9C, 0xA3, 0xAF), False)

    # Scenario box
    box = add_rounded_rect(slide, Inches(0.8), Inches(5.1), Inches(11.7), Inches(1.8), LIGHT_GREY)
    add_text_box(slide, Inches(1.0), Inches(5.3), Inches(11.3), Inches(1.4),
                 '"Imagine you are revising for an exam. You have lecture notes in OneNote, PyTorch docs '
                 'in a browser, and past exams in a PDF folder. You re-read them all, but you are not sure '
                 'what you actually remember."',
                 Pt(15), TEXT_COLOR, False, PP_ALIGN.LEFT)

    add_notes(slide,
        "SPEAKER: Semrawit | 0:30–1:30\n"
        "Cue: Wait for slide to settle.\n"
        "Walk through the three problems one by one. Pause after each.\n"
        "Reference Dunlosky 2013: active recall and practice testing are top-ranked techniques.\n"
        "The scenario should feel relatable — most students in the room have lived this.\n"
        "Key point: passive studying = low retention, fragmented materials = cognitive overload.\n"
        "Transition: 'So we asked: what if an AI could do the hard organising for you?'")

    # ── Slide 3: Solution ──────────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.8),
                 "The Solution", HEADING_SIZE, TITLE_COLOR, True)

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.2), Inches(1.5), Pt(3))
    line.fill.solid()
    line.fill.fore_color.rgb = ACCENT_BLUE
    line.line.fill.background()

    # One sentence solution (compact to leave room for the architecture image)
    box = add_rounded_rect(slide, Inches(0.8), Inches(1.4), Inches(11.7), Inches(0.9), BG_ALT)
    add_text_box(slide, Inches(1.0), Inches(1.55), Inches(11.3), Inches(0.7),
                 "StudyMind is a multi-agent AI study companion that transforms raw course materials "
                 "into interactive learning artefacts.",
                 Pt(17), TITLE_COLOR, True, PP_ALIGN.LEFT)

    # Official architecture diagram from the report (docs/system_architecture.png)
    # Native aspect ratio 3870:2529 = 1.530. At width 7.65", height = 5.00".
    arch_img = "docs/system_architecture.png"
    img_w = Inches(7.65)
    img_h = Inches(5.0)
    img_x = (SLIDE_WIDTH - img_w) / 2  # horizontally centered
    slide.shapes.add_picture(arch_img, img_x, Inches(2.45), width=img_w, height=img_h)

    add_notes(slide,
        "SPEAKER: Semrawit | 1:30–2:15\n"
        "Read the one-liner slowly. This is the elevator pitch.\n"
        "Point to the architecture diagram: Orchestrator is the router, agents are specialists.\n"
        "Key phrase: '1 Orchestrator + 3 sub-agents + 1 utility' — say it exactly.\n"
        "Do not call Progress Tracker an agent; it is a utility.\n"
        "Transition: 'Let me hand over to Dongyuan for the orchestration layer.'")

    # ── Slide 4: Orchestrator ─────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.4), Inches(11.7), Inches(0.7),
                 "Orchestrator — Routing & Classification", HEADING_SIZE, TITLE_COLOR, True)

    # 5-step flow
    steps = [
        ("Input", "User message"),
        ("Classify", "Keyword heuristic + LLM fallback"),
        ("Analyze", "RAG pipeline"),
        ("Generate", "Mind map / card / MCQ"),
        ("Respond", "Assembled output"),
    ]
    x_start = Inches(0.8)
    box_w = Inches(2.1)
    gap = Inches(0.25)
    for i, (title, desc) in enumerate(steps):
        x = x_start + i * (box_w + gap)
        box = add_rounded_rect(slide, x, Inches(1.3), box_w, Inches(1.1), BG_COLOR, ACCENT_BLUE)
        add_text_box(slide, x + Inches(0.1), Inches(1.35), box_w - Inches(0.2), Inches(0.35),
                     title, Pt(13), TITLE_COLOR, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.1), Inches(1.75), box_w - Inches(0.2), Inches(0.45),
                     desc, Pt(10), TEXT_COLOR, False, PP_ALIGN.CENTER)
        if i < len(steps) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                            x + box_w + Inches(0.04), Inches(1.7), Inches(0.17), Inches(0.2))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = ACCENT_BLUE
            arrow.line.fill.background()

    # Three feature cards below
    features = [
        ("Hybrid Classifier", "Keyword matching (zero cost) for speed. LLM fallback for ambiguous or unknown intents.", ACCENT_GREEN),
        ("Onboarding Gate", "Blocks study intents until session data is complete. Guides user through setup.", ACCENT_BLUE),
        ("Multi-Provider", "5 LLM providers. One message format, provider-specific SDK translation. Runtime switchable.", ACCENT_ORANGE),
    ]
    card_w = Inches(3.9)
    card_h = Inches(1.6)
    x = Inches(0.8)
    for title, desc, color in features:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, Inches(2.85), card_w, Pt(6))
        bar.fill.solid()
        bar.fill.fore_color.rgb = color
        bar.line.fill.background()
        card = add_rounded_rect(slide, x, Inches(2.9), card_w, card_h, BG_COLOR, color)
        add_text_box(slide, x + Inches(0.1), Inches(3.05), card_w - Inches(0.2), Inches(0.35),
                     title, Pt(15), TITLE_COLOR, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.1), Inches(3.45), card_w - Inches(0.2), Inches(0.9),
                     desc, Pt(12), TEXT_COLOR, False, PP_ALIGN.CENTER)
        x += Inches(4.2)

    add_notes(slide,
        "SPEAKER: Dongyuan | 2:15–4:00\n"
        "Walk through the 5-step flow left to right. Use hand gestures.\n"
        "Hybrid Classifier: emphasise 'zero token cost' for keywords — professors care about efficiency.\n"
        "Onboarding Gate: explain why we block incomplete sessions (prevents bad RAG results).\n"
        "Multi-Provider: mention we can swap providers without changing agent code.\n"
        "Key course concept: agentic LLM harness pattern.\n"
        "Transition: 'Before diving into the Scheduler, let me explain why we built this with plain Python instead of frameworks.'")

    # ── Slide 5: Why Plain Python? ──────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.3), Inches(11.7), Inches(0.6),
                 "Why We Chose Plain Python Over Frameworks", HEADING_SIZE, TITLE_COLOR, True)

    # Three comparison cards
    comparisons = [
        ("CUSTOM (StudyMind)", [
            "User → Orchestrator.classify_intent()",
            "→ keyword heuristic (fast, zero cost)",
            "→ LLM fallback (robust)",
            "→ route to Agent.run()",
            "→ Pydantic validation before response",
            "",
            "Code: Plain Python. Full visibility. No magic.",
        ], ACCENT_GREEN, "Full control, typed contracts, zero framework overhead"),
        ("LANGCHAIN", [
            "User → LLMChain / RetrievalQA / AgentExecutor",
            "→ Pre-built wrappers hide the routing",
            "→ Prompt templates are string-based",
            "→ Output parsing is often regex-based",
            "",
            "Good for: Quick prototypes, simple RAG chains",
            "Weak for: Custom intent routing, strict schema enforcement",
        ], RGBColor(0x94, 0xA3, 0xB8), "Abstraction hides logic; harder to debug"),
        ("LANGGRAPH", [
            "User → StateGraph → nodes (agents) → conditional edges",
            "→ Graph-based workflow definition",
            "→ Built-in persistence and human-in-the-loop",
            "",
            "Good for: Complex multi-turn workflows, research agents",
            "Weak for: Our use case is simple linear routing",
            "   (classify → analyze → generate → respond)",
            "   graph overhead adds complexity without benefit",
        ], RGBColor(0x94, 0xA3, 0xB8), "Over-engineered for simple linear pipelines"),
    ]

    card_w = Inches(4.0)
    card_h = Inches(4.8)
    gap = Inches(0.2)
    x_start = (SLIDE_WIDTH - 3 * card_w - 2 * gap) / 2

    for i, (title, bullets, color, tagline) in enumerate(comparisons):
        x = x_start + i * (card_w + gap)
        y_card = Inches(1.0)

        # Colored top bar
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y_card, card_w, Pt(6))
        bar.fill.solid()
        bar.fill.fore_color.rgb = color
        bar.line.fill.background()

        # Card body
        card = add_rounded_rect(slide, x, y_card + Pt(3), card_w, card_h, BG_COLOR, color)

        # Title
        add_text_box(slide, x + Inches(0.1), y_card + Inches(0.15), card_w - Inches(0.2), Inches(0.35),
                     title, Pt(14), color if color != RGBColor(0x94, 0xA3, 0xB8) else TITLE_COLOR, True, PP_ALIGN.CENTER)

        # Separator line
        sep = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                                      x + Inches(0.3), y_card + Inches(0.5), card_w - Inches(0.6), Pt(1))
        sep.fill.solid()
        sep.fill.fore_color.rgb = color
        sep.line.fill.background()

        # Bullet text
        bullet_text = "\n".join(bullets)
        add_text_box(slide, x + Inches(0.1), y_card + Inches(0.6), card_w - Inches(0.2), Inches(3.2),
                     bullet_text, Pt(10), TEXT_COLOR, False, PP_ALIGN.LEFT)

        # Bottom tagline
        box = add_rounded_rect(slide, x + Inches(0.1), y_card + Inches(3.9), card_w - Inches(0.2), Inches(0.6),
                               LIGHT_GREY)
        add_text_box(slide, x + Inches(0.15), y_card + Inches(4.0), card_w - Inches(0.3), Inches(0.4),
                     tagline, Pt(10), color if color != RGBColor(0x94, 0xA3, 0xB8) else TEXT_COLOR, True, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Dongyuan | 4:00–4:45\n"
        "This slide defends a key design decision: why plain Python over LangChain / LangGraph.\n"
        "StudyMind: emphasise 'full visibility, no magic' — professors value transparency.\n"
        "LangChain: pre-built wrappers hide routing; string-based prompts lack type safety.\n"
        "LangGraph: graph overhead for simple linear routing = unnecessary complexity.\n"
        "Key course concept: framework selection trade-offs — not every problem needs a framework.\n"
        "Transition: 'Now the Scheduler — the component that decides what you study and when.'")

    # ── Slide 6: Scheduler ──────────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.4), Inches(11.7), Inches(0.7),
                 "Scheduler — Deterministic Study Plans", HEADING_SIZE, TITLE_COLOR, True)

    # Left: Ebbinghaus timeline
    add_text_box(slide, Inches(0.8), Inches(1.3), Inches(5.5), Inches(0.4),
                 "Ebbinghaus Spaced Repetition", Pt(18), TEXT_COLOR, True)
    offsets = [("+1 day", ACCENT_BLUE), ("+3 days", ACCENT_GREEN),
               ("+7 days", ACCENT_ORANGE), ("+30 days", ACCENT_PURPLE)]
    x = Inches(0.8)
    for label, color in offsets:
        box = add_rounded_rect(slide, x, Inches(1.85), Inches(1.2), Inches(0.6), color)
        add_text_box(slide, x, Inches(1.95), Inches(1.2), Inches(0.4),
                     label, Pt(12), BG_COLOR, True, PP_ALIGN.CENTER)
        if x < Inches(4.2):
            arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                            x + Inches(1.2), Inches(2.05), Inches(0.3), Inches(0.15))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = TEXT_COLOR
            arrow.line.fill.background()
        x += Inches(1.5)

    add_text_box(slide, Inches(0.8), Inches(2.7), Inches(5.5), Inches(0.5),
                 "Fixed offsets = sub-millisecond, fully testable. No LLM call.",
                 SMALL_SIZE, RGBColor(0x9C, 0xA3, 0xAF))

    # Right: Exam-aware features
    add_text_box(slide, Inches(6.8), Inches(1.3), Inches(5.5), Inches(0.4),
                 "Exam-Aware Scheduling", Pt(18), TEXT_COLOR, True)
    exam_features = [
        ("Deadline Check", "If exam < 7 days away, skip new topics. Only recap weak areas."),
        ("RECAP Session", "Auto-inserted 2 days before exam. Consolidates flagged weak topics."),
    ]
    y = Inches(1.85)
    for title, desc in exam_features:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(6.8), y, Inches(0.08), Inches(0.85))
        bar.fill.solid()
        bar.fill.fore_color.rgb = ACCENT_BLUE
        bar.line.fill.background()
        add_text_box(slide, Inches(7.0), y + Inches(0.05), Inches(5.3), Inches(0.3),
                     title, Pt(14), TITLE_COLOR, True)
        add_text_box(slide, Inches(7.0), y + Inches(0.35), Inches(5.3), Inches(0.5),
                     desc, Pt(12), TEXT_COLOR)
        y += Inches(0.95)

    # Bottom: LLM polish note
    box = add_rounded_rect(slide, Inches(0.8), Inches(3.9), Inches(11.7), Inches(0.9), LIGHT_GREY)
    add_text_box(slide, Inches(1.0), Inches(4.0), Inches(11.3), Inches(0.7),
                 "Optional LLM polish is wired but disabled. Core algorithm is deterministic — same input always produces same plan.",
                 Pt(13), TEXT_COLOR, False, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Dongyuan | 4:45–6:00\n"
        "Point to the Ebbinghaus timeline: +1, +3, +7, +30 days.\n"
        "Key selling point: no LLM call = sub-millisecond, fully testable, reproducible.\n"
        "Exam-aware features: deadline check (< 7 days) and RECAP session.\n"
        "Mention that LLM polish is wired but disabled — we prioritised determinism.\n"
        "Key course concept: deterministic vs. stochastic scheduling trade-off.\n"
        "Transition: 'The Progress Tracker completes the trio — and it also needs zero LLM calls.'")

    # ── Slide 7: Progress Tracker ─────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.4), Inches(11.7), Inches(0.7),
                 "Progress Tracker — Pure Analytics", HEADING_SIZE, TITLE_COLOR, True)

    # Four metric cards
    metrics = [
        ("Completion %", "Tracks finished vs. total topics\nin the current study plan", ACCENT_GREEN),
        ("Study Streak", "Consecutive days with\nactive sessions", ACCENT_BLUE),
        ("Weak Areas", "Topics with < 60% recall\nafter 2 MCQ attempts", ACCENT_RED),
        ("Strong Areas", "Topics consistently answered\ncorrectly", ACCENT_PURPLE),
    ]
    card_w = Inches(2.8)
    card_h = Inches(1.6)
    x = Inches(0.9)
    for title, desc, color in metrics:
        box = add_rounded_rect(slide, x, Inches(1.3), card_w, card_h, BG_COLOR, color)
        add_text_box(slide, x + Inches(0.08), Inches(1.45), card_w - Inches(0.16), Inches(0.35),
                     title, Pt(15), color, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.08), Inches(1.85), card_w - Inches(0.16), Inches(0.9),
                     desc, Pt(11), TEXT_COLOR, False, PP_ALIGN.CENTER)
        x += Inches(3.1)

    # Key point: no LLM
    box = add_rounded_rect(slide, Inches(2.5), Inches(3.3), Inches(8.333), Inches(1.0), LIGHT_GREY)
    add_text_box(slide, Inches(2.5), Inches(3.45), Inches(8.333), Inches(0.7),
                 "Zero LLM calls. All metrics computed directly from SessionState — deterministic, testable, instant.",
                 Pt(15), TITLE_COLOR, True, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Dongyuan | 6:00–6:30\n"
        "Emphasise: zero LLM calls, all metrics from SessionState.\n"
        "Weak Areas flag is crucial — feeds back into the Scheduler for accelerated scheduling.\n"
        "This closes the loop: track → detect weak → schedule more → track again.\n"
        "Key course concept: feedback loop in learning systems.\n"
        "Transition: 'Now Andrin will walk you through the Analyzer and our RAG pipeline.'")

    # ── Slide 8: Analyzer + RAG Pipeline ─────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.4), Inches(11.7), Inches(0.7),
                 "Analyzer + RAG Pipeline", HEADING_SIZE, TITLE_COLOR, True)

    # Flowchart: horizontal pipeline
    stages = [
        ("Query", "Preprocess"),
        ("Hybrid", "Retrieve"),
        ("Cross-Encoder", "Rerank"),
        ("Out-of-Scope", "Check"),
        ("Topic", "Canonicalise"),
        ("LLM", "Summarise"),
    ]
    x_start = Inches(0.5)
    box_w = Inches(1.9)
    gap = Inches(0.08)
    for i, (title, subtitle) in enumerate(stages):
        x = x_start + i * (box_w + gap)
        box = add_rounded_rect(slide, x, Inches(1.2), box_w, Inches(1.0), BG_COLOR, ACCENT_GREEN)
        add_text_box(slide, x + Inches(0.05), Inches(1.3), box_w - Inches(0.1), Inches(0.35),
                     title, Pt(12), TITLE_COLOR, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.05), Inches(1.6), box_w - Inches(0.1), Inches(0.35),
                     subtitle, Pt(11), TEXT_COLOR, False, PP_ALIGN.CENTER)
        if i < len(stages) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                            x + box_w + Inches(0.01), Inches(1.55), Inches(0.1), Inches(0.2))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = ACCENT_GREEN
            arrow.line.fill.background()

    # Query preprocessing strategies
    add_text_box(slide, Inches(0.5), Inches(2.5), Inches(11.7), Inches(0.4),
                 "Query Preprocessing Strategies", Pt(18), TITLE_COLOR, True)

    strategies = [
        ("Specific", "Prepend framework name (e.g. 'PyTorch nn.Module'). Improves BGE recall. No LLM call.", ACCENT_GREEN),
        ("Broad", "LLM decomposes into 4 sub-queries. Each retrieved independently, merged with normalised scores.", ACCENT_BLUE),
        ("Follow-up", "Detect pronouns ('explain it more'). Reformulate using last 2 conversation turns.", ACCENT_ORANGE),
    ]
    x = Inches(0.5)
    for title, desc, color in strategies:
        box = add_rounded_rect(slide, x, Inches(2.95), Inches(3.9), Inches(1.6), BG_COLOR, color)
        add_text_box(slide, x + Inches(0.1), Inches(3.1), Inches(3.7), Inches(0.35),
                     title, Pt(15), TITLE_COLOR, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.1), Inches(3.5), Inches(3.7), Inches(1.0),
                     desc, Pt(12), TEXT_COLOR, False, PP_ALIGN.CENTER)
        x += Inches(4.2)

    # Out-of-scope detection — single highlighted feature (kept).
    # Weak-area reinforcement moved to backup / Q&A material to reduce slide density.
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.5), Inches(4.8), Inches(0.08), Inches(0.6))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT_RED
    bar.line.fill.background()
    add_text_box(slide, Inches(0.7), Inches(4.85), Inches(12), Inches(0.3),
                 "Out-of-Scope Detection", Pt(14), TITLE_COLOR, True)
    add_text_box(slide, Inches(0.7), Inches(5.15), Inches(12), Inches(0.25),
                 "Max cross-encoder score < -2.0 → short-circuit before any LLM summarisation call",
                 Pt(12), TEXT_COLOR)

    add_notes(slide,
        "SPEAKER: Andrin | 6:30–8:00\n"
        "Walk through the 6-stage pipeline left to right.\n"
        "Query preprocessing: explain the three strategies (specific, broad, follow-up).\n"
        "Hybrid retrieval: BM25 + vector → RRF. Cross-encoder reranking.\n"
        "Out-of-Scope: max score < -2.0 short-circuits before LLM call.\n"
        "Weak-Area Reinforcement: < 60% recall after 2 attempts triggers extra chunks.\n"
        "Key course concept: Retrieval-Augmented Generation with hybrid retrieval.\n"
        "Transition: 'Once the Analyzer has structured the context, the Generator produces learning artefacts.'")

    # ── Slide 9: Generator Bridge ──────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.7),
                 "Generator — Learning Artefacts", HEADING_SIZE, TITLE_COLOR, True)

    add_text_box(slide, Inches(0.8), Inches(1.2), Inches(11.7), Inches(0.4),
                 "The Generator consumes structured AnalyzerOutput to produce three validated artefacts:",
                 BODY_SIZE, TEXT_COLOR)

    artefacts = [
        ("Mind Maps", "Mermaid syntax\nValidated by regex before rendering", ACCENT_ORANGE),
        ("Concept Cards", "5 fixed sections:\nDefinition, When to Use, Key API, Code, Pitfall\nParser-validated", ACCENT_GREEN),
        ("MCQs", "Pydantic model + field validation\nQuestion, choices A–D, correct answer, explanation", ACCENT_BLUE),
    ]
    x = Inches(1.0)
    for title, desc, color in artefacts:
        box = add_rounded_rect(slide, x, Inches(1.8), Inches(3.7), Inches(2.2), BG_ALT, color)
        add_text_box(slide, x + Inches(0.1), Inches(2.0), Inches(3.5), Inches(0.4),
                     title, Pt(18), color, True, PP_ALIGN.CENTER)
        add_text_box(slide, x + Inches(0.1), Inches(2.5), Inches(3.5), Inches(1.3),
                     desc, Pt(13), TEXT_COLOR, False, PP_ALIGN.CENTER)
        x += Inches(4.1)

    # Retry logic box
    box = add_rounded_rect(slide, Inches(0.8), Inches(4.4), Inches(11.7), Inches(0.8), LIGHT_GREY)
    add_text_box(slide, Inches(1.0), Inches(4.6), Inches(11.3), Inches(0.4),
                 "Retry Logic: One retry at lower temperature (0.3 → 0.1) if validation fails. "
                 "Structural correctness before the user sees anything.",
                 Pt(14), TEXT_COLOR, False, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Andrin | 8:00–8:45\n"
        "Three artefacts: mind maps, concept cards, MCQs.\n"
        "Validation is key: Mermaid regex, 5-section parser, Pydantic model.\n"
        "Retry logic: one retry at lower temperature if validation fails.\n"
        "Key course concept: LLM output validation — structural correctness before user sees anything.\n"
        "Transition: 'Robin will now show you the system in action.'")

    # ── Slide 10: Live Demo (unified transition) ────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(1), Inches(0.8), Inches(11.333), Inches(1),
                 "Live Demo", Pt(44), TITLE_COLOR, True, PP_ALIGN.CENTER)

    # ── Row 1: Core Features ──
    add_text_box(slide, Inches(0.8), Inches(2.0), Inches(11.7), Inches(0.4),
                 "Core Features", Pt(18), TEXT_COLOR, True)
    steps_demo = [("Onboarding", ACCENT_ORANGE), ("Overview", ACCENT_ORANGE),
                  ("Mind Map", ACCENT_ORANGE), ("Concept Card", ACCENT_ORANGE)]
    x = Inches(2.0)
    for step, color in steps_demo:
        box = add_rounded_rect(slide, x, Inches(2.5), Inches(2.1), Inches(0.5), color)
        add_text_box(slide, x, Inches(2.55), Inches(2.1), Inches(0.4),
                     step, Pt(13), BG_COLOR, True, PP_ALIGN.CENTER)
        x += Inches(2.4)

    # ── Row 2: Scheduler & Exams ──
    add_text_box(slide, Inches(0.8), Inches(3.4), Inches(11.7), Inches(0.4),
                 "Scheduler & Exams", Pt(18), TEXT_COLOR, True)
    steps_demo2 = [("Schedule", ACCENT_BLUE), ("Progress Check", ACCENT_BLUE),
                   ("Exam Registration", ACCENT_BLUE), ("RECAP Session", ACCENT_BLUE)]
    x = Inches(2.0)
    for step, color in steps_demo2:
        box = add_rounded_rect(slide, x, Inches(3.9), Inches(2.1), Inches(0.5), color)
        add_text_box(slide, x, Inches(3.95), Inches(2.1), Inches(0.4),
                     step, Pt(13), BG_COLOR, True, PP_ALIGN.CENTER)
        x += Inches(2.4)

    add_notes(slide,
        "SPEAKER: Robin | 8:45–12:15\n"
        "This is a transition slide — pause and let the audience read.\n"
        "Demo flow: onboarding → overview → mind map → concept card → schedule → progress → exam → RECAP.\n"
        "Pre-warmed: run the app before the presentation to avoid cold-start latency.\n"
        "Have backup screenshots ready on your phone in case of network failure.\n"
        "Narrate latency: 'While the LLM thinks, let me explain what just happened.'\n"
        "Keep the demo under 3.5 minutes. Cut features if running long.")

    # ── Slide 11: Video Demo ───────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(1), Inches(0.4), Inches(11.333), Inches(0.8),
                 "StudyMind in Action", HEADING_SIZE, TITLE_COLOR, True, PP_ALIGN.CENTER)

    # Embed the demo video (centered, filling most of the slide)
    video_path = "VideoDemo_StudyMind.mov"
    video_left = Inches(1.5)
    video_top = Inches(1.4)
    video_width = Inches(10.333)
    video_height = Inches(5.5)
    slide.shapes.add_movie(video_path, video_left, video_top, video_width, video_height)

    add_notes(slide,
        "SPEAKER: Robin | 12:15–12:45\n"
        "This slide plays the pre-recorded demo video.\n"
        "The video shows the full user journey: onboarding → mind map → concept card → scheduler → progress tracker.\n"
        "No live risk — the video is the fallback if the live demo failed or ran long.\n"
        "Transition: 'That was the system in action. Let me connect what you saw back to the course.'")

    # ── Slide 12: What We Learned ──────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.7),
                 "What We Learned — Course Concepts Applied", HEADING_SIZE, TITLE_COLOR, True)

    concepts = [
        ("1", "Agentic LLM Harness", "Central Orchestrator routes to single-purpose agents with typed I/O contracts",
         ACCENT_BLUE),
        ("2", "Retrieval-Augmented Generation", "Hybrid BM25 + vector → RRF. Cross-encoder reranking for grounded responses",
         ACCENT_GREEN),
        ("3", "Typed Contracts & Validation", "Pydantic v2 models enforce schema. Regex + field validators catch malformed outputs",
         ACCENT_ORANGE),
        ("4", "LLM Evaluation Strategies", "Single retry with temperature scheduling. Structural validation: Mermaid regex, 5-section parser, Pydantic validation",
         ACCENT_PURPLE),
        ("5", "Multi-Provider Abstraction", "One message format, provider-specific SDK translation. Any agent tested against any of 5 providers",
         ACCENT_BLUE),
    ]
    y = Inches(1.4)
    for num, title, desc, color in concepts:
        # Number box
        num_box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), y, Inches(0.4), Inches(0.4))
        num_box.fill.solid()
        num_box.fill.fore_color.rgb = color
        num_box.line.fill.background()
        add_text_box(slide, Inches(0.8), y + Inches(0.05), Inches(0.4), Inches(0.3),
                     num, Pt(12), BG_COLOR, True, PP_ALIGN.CENTER)

        add_text_box(slide, Inches(1.4), y, Inches(10.5), Inches(0.3),
                     title, Pt(16), TITLE_COLOR, True)
        add_text_box(slide, Inches(1.4), y + Inches(0.3), Inches(10.5), Inches(0.6),
                     desc, SMALL_SIZE, TEXT_COLOR)
        y += Inches(1.05)

    add_notes(slide,
        "SPEAKER: Andrin | 12:45–13:30\n"
        "This slide connects every technical choice back to course concepts.\n"
        "Go through each point slowly. Professors want to see that you learned the theory.\n"
        "Agentic LLM Harness: single-purpose agents with typed contracts — this is the core pattern.\n"
        "RAG: hybrid retrieval + reranking — show you understand grounding.\n"
        "Validation: Pydantic v2 + regex — not just 'we checked JSON', we checked schema and semantics.\n"
        "LLM Evaluation: temperature scheduling, structural validation — evaluation strategy.\n"
        "Multi-Provider: abstraction layer — software engineering principle.\n"
        "Transition: 'Of course, no project is perfect. Let me be transparent about our limitations.'")

    # ── Slide 13: Limitations ──────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.7),
                 "Known Limitations", HEADING_SIZE, TITLE_COLOR, True)

    limitations = [
        ("Hallucination Risk", "RAG grounding mitigates but cannot eliminate hallucination, particularly when retrieval coverage is partial.",
         ACCENT_RED),
        ("Scope Detection Sensitivity", "Cross-encoder threshold must be calibrated per deployment. Empty vector store may reject valid queries.",
         ACCENT_ORANGE),
        ("Scheduler Assumptions", "Fixed Ebbinghaus offsets (+1, +3, +7, +30 days). SM-2 or FSRS would adapt to individual recall performance.",
         ACCENT_BLUE),
        ("No Quantitative Evaluation", "Manual validation only. A controlled user study is the necessary next step for pedagogical effectiveness claims.",
         ACCENT_PURPLE),
    ]
    y = Inches(1.4)
    for title, desc, color in limitations:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), y, Inches(0.08), Inches(0.7))
        bar.fill.solid()
        bar.fill.fore_color.rgb = color
        bar.line.fill.background()
        add_text_box(slide, Inches(1.0), y + Inches(0.05), Inches(10.5), Inches(0.3),
                     title, Pt(16), TITLE_COLOR, True)
        add_text_box(slide, Inches(1.0), y + Inches(0.35), Inches(10.5), Inches(0.55),
                     desc, SMALL_SIZE, TEXT_COLOR)
        y += Inches(1.05)

    # Tone note (positioned below the 4 limitation items: 1.4 + 4*1.05 = 5.6)
    box = add_rounded_rect(slide, Inches(0.8), Inches(5.85), Inches(11.7), Inches(0.8), LIGHT_GREY)
    add_text_box(slide, Inches(1.0), Inches(6.05), Inches(11.3), Inches(0.4),
                 '"We chose to ship a working MVP and validate the architecture first."',
                 Pt(15), TEXT_COLOR, False, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Semrawit | 13:30–14:15\n"
        "Be honest and confident. Professors respect teams that know their weaknesses.\n"
        "Hallucination: RAG helps but does not eliminate. Partial retrieval = plausible but wrong answers.\n"
        "Scope detection: threshold calibration is deployment-specific. Empty store rejects valid queries.\n"
        "Scheduler: fixed offsets (Ebbinghaus) vs. adaptive (SM-2/FSRS) — acknowledge the gap.\n"
        "No quantitative evaluation: manual validation only. A user study is the next step.\n"
        "Key phrase: 'We chose to ship a working MVP and validate the architecture first.'\n"
        "Transition: 'Here is what we would do next.'")

    # ── Slide 14: Future Work ──────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.7),
                 "Future Work", HEADING_SIZE, TITLE_COLOR, True)

    future_items = [
        ("SM-2 or FSRS Algorithm", "Adaptive spaced repetition to replace fixed Ebbinghaus offsets", ACCENT_BLUE),
        ("Controlled User Study", "Pre/post-test scores across treatment and control groups", ACCENT_GREEN),
        ("Docker + CI/CD Maturity", "GitHub Actions workflow needs full test matrix and deployable artefacts", ACCENT_ORANGE),
        ("Expanded Vector Store", "More frameworks beyond PyTorch", ACCENT_PURPLE),
    ]
    y = Inches(1.4)
    for title, desc, color in future_items:
        # Arrow icon
        arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(0.8), y + Inches(0.05), Inches(0.4), Inches(0.25))
        arrow.fill.solid()
        arrow.fill.fore_color.rgb = color
        arrow.line.fill.background()
        add_text_box(slide, Inches(1.4), y, Inches(5), Inches(0.3),
                     title, Pt(16), TITLE_COLOR, True)
        add_text_box(slide, Inches(1.4), y + Inches(0.3), Inches(10), Inches(0.35),
                     desc, SMALL_SIZE, TEXT_COLOR)
        y += Inches(0.85)

    add_notes(slide,
        "SPEAKER: Semrawit | 14:15–14:45\n"
        "Show that you have a roadmap, not just a demo.\n"
        "SM-2/FSRS: mention that adaptive algorithms are the industry standard (Anki uses SM-2).\n"
        "User study: pre/post-test design — this is the gold standard for pedagogical claims.\n"
        "CI/CD maturity: acknowledge that DevOps was not the focus, but you know what is missing.\n"
        "Expanded vector store: more frameworks = more courses = broader adoption.\n"
        "Transition: 'Let me bring this back to why it matters.'")

    # ── Slide 15: Conclusion ───────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide, BG_ALT)

    add_text_box(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.7),
                 "Conclusion", HEADING_SIZE, TITLE_COLOR, True)

    # Three problems → solutions mapping
    # 'x' / 'check' markers added so the contrast does not rely on colour alone
    # (red-green colour-blindness safety).
    mappings = [
        ("\u2717  Passive Studying", "→", "\u2713  Active Recall", "Mind maps, concept cards, MCQs", ACCENT_RED, ACCENT_GREEN),
        ("\u2717  Fragmented Materials", "→", "\u2713  Unified Knowledge Base", "RAG queryable documentation", ACCENT_RED, ACCENT_BLUE),
        ("\u2717  No Feedback", "→", "\u2713  Weak-Area Detection", "Accelerated scheduling for weak topics", ACCENT_RED, ACCENT_PURPLE),
    ]
    y = Inches(1.5)
    for problem, arrow, solution, detail, p_color, s_color in mappings:
        # Problem
        p_box = add_rounded_rect(slide, Inches(0.8), y, Inches(3.5), Inches(0.6), p_color)
        add_text_box(slide, Inches(0.8), y + Inches(0.12), Inches(3.5), Inches(0.35),
                     problem, Pt(13), BG_COLOR, True, PP_ALIGN.CENTER)

        # Arrow
        arrow_shape = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(4.4), y + Inches(0.15), Inches(0.8), Inches(0.3))
        arrow_shape.fill.solid()
        arrow_shape.fill.fore_color.rgb = TEXT_COLOR
        arrow_shape.line.fill.background()

        # Solution
        s_box = add_rounded_rect(slide, Inches(5.3), y, Inches(3.5), Inches(0.6), s_color)
        add_text_box(slide, Inches(5.3), y + Inches(0.12), Inches(3.5), Inches(0.35),
                     solution, Pt(13), BG_COLOR, True, PP_ALIGN.CENTER)

        # Detail
        add_text_box(slide, Inches(9.0), y + Inches(0.12), Inches(3.5), Inches(0.35),
                     detail, Pt(12), TEXT_COLOR, False, PP_ALIGN.LEFT)

        y += Inches(1.0)

    # Closing sentence
    box = add_rounded_rect(slide, Inches(2), Inches(5.0), Inches(9.333), Inches(1.4), BG_COLOR, ACCENT_BLUE)
    add_text_box(slide, Inches(2), Inches(5.2), Inches(9.333), Inches(1.0),
                 '"A small team can build a multi-agent learning assistant in one semester."',
                 Pt(20), TITLE_COLOR, True, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: Semrawit | 14:45–15:30\n"
        "This is the closing arc. Walk through the three problem-solution mappings slowly.\n"
        "Pause after each row. Let the visual sink in.\n"
        "Passive studying → active recall: mind maps, cards, MCQs.\n"
        "Fragmented materials → unified knowledge base: RAG makes docs queryable.\n"
        "No feedback → weak-area detection: scheduler accelerates weak topics.\n"
        "Closing quote: 'A small team can build a multi-agent learning assistant in one semester.'\n"
        "Say it with confidence. This is the takeaway.\n"
        "Transition: 'Thank you. We would be happy to take your questions.'")

    # ── Slide 16: Q&A ──────────────────────────────────────────────────────
    slide = prs.slides.add_slide(blank_layout)
    set_slide_bg(slide)

    add_text_box(slide, Inches(1), Inches(2.8), Inches(11.333), Inches(1.2),
                 "Questions?", Pt(54), ACCENT_BLUE, True, PP_ALIGN.CENTER)

    add_text_box(slide, Inches(1), Inches(4.2), Inches(11.333), Inches(0.5),
                 "Thank you for your attention", SUBTITLE_SIZE, TEXT_COLOR, False, PP_ALIGN.CENTER)

    # Contact / team
    add_text_box(slide, Inches(1), Inches(5.0), Inches(11.333), Inches(0.4),
                 "Semrawit  ·  Dongyuan  ·  Andrin  ·  Robin", SMALL_SIZE, TEXT_COLOR, False, PP_ALIGN.CENTER)

    add_notes(slide,
        "SPEAKER: All | 15:30–15:45\n"
        "Smile. Make eye contact. Do not rush.\n"
        "Q&A prep: expected questions and who answers.\n"
        "- Why not SM-2? → Dongyuan: 'We prioritised determinism and testability first.'\n"
        "- How do you prevent hallucination? → Andrin: 'RAG grounding + Pydantic validation + retry logic.'\n"
        "- Why 5 providers? → Dongyuan: 'Resilience and cost optimisation via runtime switching.'\n"
        "- Did you evaluate learning outcomes? → Semrawit: 'Not yet — a controlled user study is our top future work.'\n"
        "If you do not know, say 'We did not explore that, but it is a great direction.'")

    # ── Save ───────────────────────────────────────────────────────────────
    output_path = "/Users/dongyuangao/Desktop/devopsLlm_group2/Group-2/StudyMind_Presentation.pptx"
    prs.save(output_path)
    print(f"Presentation saved to: {output_path}")
    print(f"Total slides: {len(prs.slides)}")


if __name__ == "__main__":
    create_presentation()
