"""Generate the StudyMind system architecture diagram as a PNG.

This script produces ``docs/system_architecture.png`` using matplotlib only.
Re-run it whenever the architecture changes:

    python3 scripts/generate_architecture.py

The output is a publication-quality 300-dpi PNG suitable for embedding in the
report and slide deck.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

# ---------------------------------------------------------------------------
# Color palette (HSLU-friendly, professional)
# ---------------------------------------------------------------------------
USER_COLOR = "#FFE9A8"         # soft amber  - external user
ORCH_COLOR = "#FFB347"         # warm orange - orchestrator (router)
AGENT_COLOR = "#A8D8EA"        # sky blue   - LLM-backed agents
UTIL_COLOR = "#C5E1A5"         # soft green - deterministic utility
DATA_COLOR = "#E1BEE7"         # soft lilac - state / data
EDGE_COLOR = "#555555"         # arrows
BORDER_COLOR = "#333333"       # borders


def add_box(
    ax,
    x: float,
    y: float,
    width: float,
    height: float,
    text: str,
    color: str,
    fontsize: int = 10,
    fontweight: str = "bold",
) -> None:
    """Draw a rounded rectangle with centered text."""
    box = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0.05,rounding_size=0.15",
        linewidth=1.4,
        edgecolor=BORDER_COLOR,
        facecolor=color,
    )
    ax.add_patch(box)
    ax.text(
        x + width / 2,
        y + height / 2,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight=fontweight,
        color="#222222",
    )


def add_arrow(
    ax,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str = "",
    style: str = "-|>",
    color: str = EDGE_COLOR,
    label_offset: tuple[float, float] = (0.0, 0.12),
    curve: float = 0.0,
    lw: float = 1.6,
) -> None:
    """Draw a labelled arrow between two anchor points.

    Parameters
    ----------
    curve:
        Curvature for ``connectionstyle="arc3,rad=..."``.  Positive values
        bow to the right, negative to the left.
    """
    kwargs = {
        "arrowstyle": style,
        "mutation_scale": 16,
        "linewidth": lw,
        "color": color,
    }
    if curve:
        kwargs["connectionstyle"] = f"arc3,rad={curve}"

    arrow = FancyArrowPatch(start, end, **kwargs)
    ax.add_patch(arrow)
    if label:
        mx = (start[0] + end[0]) / 2 + label_offset[0]
        my = (start[1] + end[1]) / 2 + label_offset[1]
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=8,
            style="italic",
            color="#444444",
        )


def main() -> None:
    fig, ax = plt.subplots(figsize=(13, 8.5))
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 10)
    ax.axis("off")

    # -- Title -------------------------------------------------------------
    ax.text(
        7,
        9.55,
        "StudyMind — Multi-Agent System Architecture",
        ha="center",
        va="center",
        fontsize=15,
        fontweight="bold",
        color="#222222",
    )

    # -- User --------------------------------------------------------------
    add_box(ax, 0.4, 7.6, 2.2, 1.0, "Student\n(Chainlit UI)", USER_COLOR, 10)

    # -- Orchestrator ------------------------------------------------------
    add_box(
        ax,
        4.0,
        7.6,
        3.2,
        1.0,
        "Orchestrator\n(intent classifier + router)",
        ORCH_COLOR,
        10,
    )

    # -- Sub-agents row ----------------------------------------------------
    add_box(ax, 0.3, 4.8, 2.6, 1.5, "Analyzer\n— RAG retrieval\n— scope check\n— summarize", AGENT_COLOR, 9)
    add_box(ax, 3.4, 4.8, 2.6, 1.5, "Generator\n— mind maps\n— concept cards\n— MCQs", AGENT_COLOR, 9)
    add_box(ax, 6.5, 4.8, 2.6, 1.5, "Scheduler\n— deterministic\n— Ebbinghaus\n— exam-aware", UTIL_COLOR, 9)
    add_box(ax, 9.6, 4.8, 2.6, 1.5, "Progress Tracker\n(utility)\n— streak / weak\n— recommendation", UTIL_COLOR, 9)

    # -- LLM provider layer -----------------------------------------------
    add_box(
        ax,
        0.3,
        2.8,
        5.7,
        1.0,
        "StudyMindLLMClient\nAnthropic  ·  OpenAI  ·  Ollama (local & cloud)  ·  Google Gemini",
        "#FFCCBC",
        9,
    )

    # -- RAG store --------------------------------------------------------
    add_box(
        ax,
        6.5,
        2.8,
        2.6,
        1.0,
        "Vector Store\n(Chroma / FAISS + BM25)",
        DATA_COLOR,
        9,
    )

    # -- Session State ----------------------------------------------------
    add_box(
        ax,
        9.6,
        2.8,
        2.6,
        1.0,
        "SessionState\n(profile · progress · exams)",
        DATA_COLOR,
        9,
    )

    # -- Output card ------------------------------------------------------
    add_box(
        ax,
        4.0,
        0.6,
        6.0,
        1.0,
        "OrchestratorResponse\nmarkdown message  +  typed Pydantic payload",
        "#FFE0B2",
        10,
    )

    # ---------------------------------------------------------------------
    # Arrows
    # ---------------------------------------------------------------------
    # User <-> Orchestrator
    add_arrow(ax, (2.6, 8.1), (4.0, 8.1), "query", lw=2.0)
    add_arrow(ax, (4.0, 7.95), (2.6, 7.95), "response", label_offset=(0, -0.22), lw=2.0)

    # Orchestrator -> sub-agents (slight outward curves)
    add_arrow(ax, (4.6, 7.6), (1.6, 6.3), "", curve=-0.08)
    add_arrow(ax, (5.2, 7.6), (4.7, 6.3), "", curve=-0.03)
    add_arrow(ax, (5.8, 7.6), (7.8, 6.3), "", curve=0.03)
    add_arrow(ax, (6.5, 7.6), (10.9, 6.3), "", curve=0.08)

    # Analyzer -> Generator (context hand-off)
    add_arrow(ax, (2.9, 5.5), (3.4, 5.5), "ctx", label_offset=(0, 0.12), color="#0077B6")

    # Sub-agents -> shared dependencies (curved to avoid crossing boxes)
    add_arrow(ax, (1.6, 4.8), (3.0, 3.8), "", curve=-0.10, color="#555555")   # Analyzer -> LLM client
    add_arrow(ax, (4.7, 4.8), (3.4, 3.8), "", curve=0.10, color="#555555")    # Generator -> LLM client
    add_arrow(ax, (1.9, 4.8), (7.5, 3.8), "", curve=-0.18, color="#555555")  # Analyzer -> Vector Store
    add_arrow(ax, (7.8, 4.8), (10.9, 3.8), "", curve=0.12, color="#555555")   # Scheduler -> SessionState
    add_arrow(ax, (10.9, 4.8), (10.9, 3.8), "", color="#555555")              # Progress -> SessionState

    # Sub-agents -> OrchestratorResponse (spread landing points so they don't overlap)
    dest_xs = [5.0, 6.0, 8.0, 9.0]
    for src_x, dst_x in zip((1.6, 4.7, 7.8, 10.9), dest_xs):
        add_arrow(ax, (src_x, 4.8), (dst_x, 1.6), "", color="#888888", curve=0.05)

    # ---------------------------------------------------------------------
    # Legend
    # ---------------------------------------------------------------------
    legend_handles = [
        mpatches.Patch(color=USER_COLOR, label="External user"),
        mpatches.Patch(color=ORCH_COLOR, label="Orchestrator (router)"),
        mpatches.Patch(color=AGENT_COLOR, label="LLM-backed sub-agent"),
        mpatches.Patch(color=UTIL_COLOR, label="Deterministic component"),
        mpatches.Patch(color=DATA_COLOR, label="State / data store"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower left",
        bbox_to_anchor=(0.0, -0.02),
        ncol=5,
        frameon=False,
        fontsize=8,
    )

    # ---------------------------------------------------------------------
    # Save
    # ---------------------------------------------------------------------
    out_dir = Path(__file__).resolve().parent.parent / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "system_architecture.png"

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved diagram to {out_path}")


if __name__ == "__main__":
    main()
