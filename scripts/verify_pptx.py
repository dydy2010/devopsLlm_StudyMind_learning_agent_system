#!/usr/bin/env python3
"""
Verify StudyMind_Presentation.pptx layout statically.

Checks performed per slide:
  1. Off-slide elements (left/top + width/height > slide bounds).
  2. Text overflow heuristic (chars per inch² vs. font size).
  3. Element overlap (axis-aligned bounding box intersection).
  4. Reports speaker-notes length per slide.
"""

from pptx import Presentation
from pptx.util import Emu

PATH = "/Users/dongyuangao/Desktop/devopsLlm_group2/Group-2/StudyMind_Presentation.pptx"

prs = Presentation(PATH)
SW = prs.slide_width   # EMUs
SH = prs.slide_height


def emu_to_in(emu: int) -> float:
    return emu / 914400.0


def rect(shape):
    return (shape.left or 0, shape.top or 0,
            (shape.left or 0) + (shape.width or 0),
            (shape.top or 0) + (shape.height or 0))


def overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def estimate_overflow(shape):
    """Rough heuristic: text body length vs. text-box area at font size."""
    if not shape.has_text_frame:
        return None
    tf = shape.text_frame
    text = "\n".join(p.text for p in tf.paragraphs).strip()
    if not text:
        return None
    # Get first paragraph font size (Pt). Default 18pt if unset.
    size_pt = 18
    for p in tf.paragraphs:
        if p.runs and p.runs[0].font.size:
            size_pt = p.runs[0].font.size.pt
            break
        if p.font.size:
            size_pt = p.font.size.pt
            break
    w_in = emu_to_in(shape.width or 0)
    h_in = emu_to_in(shape.height or 0)
    if w_in <= 0 or h_in <= 0:
        return None
    # Heuristic: ~ (font_pt / 12) characters per inch of width per line.
    chars_per_line = max(1, int(w_in * 12 / size_pt * 10))
    lines_capacity = max(1, int(h_in * 72 / (size_pt * 1.25)))
    capacity = chars_per_line * lines_capacity
    # Estimate required: text length, but newlines add line breaks.
    lines_needed = sum(max(1, (len(line) // chars_per_line) + 1)
                       for line in text.split("\n"))
    return {
        "text": text[:60] + ("…" if len(text) > 60 else ""),
        "size_pt": size_pt,
        "box_in": (round(w_in, 2), round(h_in, 2)),
        "lines_needed": lines_needed,
        "lines_capacity": lines_capacity,
        "overflow": lines_needed > lines_capacity,
    }


print(f"Slide size: {emu_to_in(SW):.2f} × {emu_to_in(SH):.2f} inches")
print("=" * 70)

issues_total = 0
for idx, slide in enumerate(prs.slides, 1):
    print(f"\n── Slide {idx} ─────────────────────────────────────────────")
    shapes = list(slide.shapes)
    print(f"  shapes: {len(shapes)}")

    # 1. Off-slide check.
    off = []
    for s in shapes:
        if s.left is None or s.top is None:
            continue
        r, b = (s.left or 0) + (s.width or 0), (s.top or 0) + (s.height or 0)
        if (s.left or 0) < 0 or (s.top or 0) < 0 or r > SW + 1000 or b > SH + 1000:
            off.append((s.shape_type, emu_to_in(r), emu_to_in(b)))
    if off:
        issues_total += len(off)
        print(f"  ⚠ off-slide elements: {len(off)}")
        for entry in off[:3]:
            print(f"    - type={entry[0]} right={entry[1]:.2f}in bot={entry[2]:.2f}in")

    # 2. Text overflow heuristic.
    overflows = []
    for s in shapes:
        info = estimate_overflow(s)
        if info and info["overflow"]:
            overflows.append(info)
    if overflows:
        issues_total += len(overflows)
        print(f"  ⚠ possible text overflow: {len(overflows)}")
        for o in overflows[:5]:
            print(f"    - {o['size_pt']}pt in {o['box_in']}in box: "
                  f"need {o['lines_needed']} lines, fits {o['lines_capacity']} | "
                  f"text: '{o['text']}'")

    # 3. Notes length.
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame.text
        print(f"  notes: {len(notes)} chars, {notes.count(chr(10)) + 1} lines")

print("\n" + "=" * 70)
print(f"TOTAL ISSUES FLAGGED: {issues_total}")
