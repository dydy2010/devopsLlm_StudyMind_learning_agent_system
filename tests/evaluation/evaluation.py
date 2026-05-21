# ruff: noqa: E402
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

"""
StudyMind — Full Pipeline Evaluation

Evaluates the top 5 pipeline metrics:

1. End-to-end task success rate
2. Intent classification accuracy
3. Context precision / context recall proxy
4. Faithfulness / groundedness
5. Artefact validity rate

Run from the project root:

    python -m scripts.evaluate_pipeline
    python -m scripts.evaluate_pipeline structural
    python -m scripts.evaluate_pipeline intent
    python -m scripts.evaluate_pipeline retrieval
    python -m scripts.evaluate_pipeline judge
    python -m scripts.evaluate_pipeline e2e
    python -m scripts.evaluate_pipeline all

Requirements:
  - RAG index built:  python -m studymind.rag.ingestion
  - .env configured for the generation provider used by StudyMind
  - OPENAI_API_KEY must be available for judge runs, because the evaluator
    explicitly uses a different model from the artefact generator.

Important:
  The evaluator model must be different from the generator model.
  This script enforces that by defaulting the judge to OpenAI gpt-4o.
"""

# ─────────────────────────────────────────────────────────────────────────────
# Path bootstrap
# ─────────────────────────────────────────────────────────────────────────────


def _find_root() -> Path:
    here = Path(__file__).resolve().parent
    for candidate in [here, *here.parents]:
        if (candidate / "pyproject.toml").exists():
            return candidate
    raise RuntimeError("Could not find project root (no pyproject.toml found upstream).")


ROOT = _find_root()
SRC = ROOT / "src"

os.chdir(ROOT)
sys.path.insert(0, str(SRC))

from studymind.agents.analyzer import AnalyzerAgent
from studymind.agents.generator import GeneratorAgent
from studymind.agents.orchestrator import OrchestratorAgent
from studymind.core.config import settings
from studymind.core.schemas import ProficiencyLevel, UserIntent
from studymind.core.session_state import SessionState

# ─────────────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────────────

JUDGE_PROVIDER = "openai"
JUDGE_MODEL = "gpt-4o"

VALID_ANSWERS = {"A", "B", "C", "D"}

CONCEPT_CARD_FIELDS = ("definition", "when_to_use", "key_api", "code_example", "pitfall")


# ─────────────────────────────────────────────────────────────────────────────
# Evaluation test cases
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class EvalCase:
    label: str
    query: str
    expected_intent: UserIntent
    artefact_type: str
    expected_topic_keywords: tuple[str, ...]
    expected_in_scope: bool = True


TEST_CASES: list[EvalCase] = [
    EvalCase(
        label="Autograd overview",
        query="give me an overview of autograd",
        expected_intent=UserIntent.GET_OVERVIEW,
        artefact_type="overview",
        expected_topic_keywords=("autograd", "gradient", "automatic differentiation"),
    ),
    EvalCase(
        label="Autograd mind map",
        query="mindmap for autograd",
        expected_intent=UserIntent.GENERATE_MINDMAP,
        artefact_type="mindmap",
        expected_topic_keywords=("autograd", "gradient", "backward"),
    ),
    EvalCase(
        label="nn.Module mind map",
        query="mindmap for nn.Module",
        expected_intent=UserIntent.GENERATE_MINDMAP,
        artefact_type="mindmap",
        expected_topic_keywords=("module", "nn.module", "layer", "forward"),
    ),
    EvalCase(
        label="DataLoader concept card",
        query="explain DataLoader",
        expected_intent=UserIntent.EXPLAIN_CONCEPT,
        artefact_type="concept_card",
        expected_topic_keywords=("dataloader", "dataset", "batch", "shuffle"),
    ),
    EvalCase(
        label="Tensor concept card",
        query="explain tensors",
        expected_intent=UserIntent.EXPLAIN_CONCEPT,
        artefact_type="concept_card",
        expected_topic_keywords=("tensor", "shape", "dtype", "device"),
    ),
    EvalCase(
        label="Tensor MCQs",
        query="quiz me on tensors",
        expected_intent=UserIntent.PRACTICE_MCQ,
        artefact_type="mcq",
        expected_topic_keywords=("tensor", "shape", "dtype", "operation"),
    ),
    EvalCase(
        label="Autograd MCQs",
        query="quiz me on autograd",
        expected_intent=UserIntent.PRACTICE_MCQ,
        artefact_type="mcq",
        expected_topic_keywords=("autograd", "gradient", "backward"),
    ),
    EvalCase(
        label="Study schedule",
        query="create my study schedule",
        expected_intent=UserIntent.SCHEDULE_SESSION,
        artefact_type="schedule",
        expected_topic_keywords=("schedule", "review", "study"),
    ),
    EvalCase(
        label="Progress check",
        query="how am I doing?",
        expected_intent=UserIntent.CHECK_PROGRESS,
        artefact_type="progress",
        expected_topic_keywords=("progress", "completion", "weak", "strong"),
    ),
    EvalCase(
        label="Out-of-scope React query",
        query="explain React hooks",
        expected_intent=UserIntent.EXPLAIN_CONCEPT,
        artefact_type="oos",
        expected_topic_keywords=("react", "hooks"),
        expected_in_scope=False,
    ),
]


# ─────────────────────────────────────────────────────────────────────────────
# Judge prompt
# ─────────────────────────────────────────────────────────────────────────────

JUDGE_SYSTEM = """\
You are an expert evaluator of AI-generated educational content for postgraduate
students learning PyTorch.

Evaluate the artefact strictly against the provided retrieved context.

Score the artefact on exactly four dimensions using integers from 1 to 5:

1 = very poor  |  2 = poor  |  3 = acceptable  |  4 = good  |  5 = excellent

Dimensions:
- faithfulness:          Are the claims supported by the retrieved context?
- factual_accuracy:      Is the PyTorch content technically correct?
- pedagogical_value:     Does the artefact support active learning and recall?
- level_appropriateness: Is the depth suitable for an intermediate postgraduate learner?

Respond with ONLY valid JSON, no markdown, no prose, no fences:

{
  "faithfulness": <int>,
  "factual_accuracy": <int>,
  "pedagogical_value": <int>,
  "level_appropriateness": <int>,
  "unsupported_claims": ["short claim 1", "short claim 2"],
  "reasoning": "<one concise sentence>"
}
"""


# ─────────────────────────────────────────────────────────────────────────────
# Display helpers
# ─────────────────────────────────────────────────────────────────────────────

_W = 72  # output width


def _section(num: str, title: str, description: str) -> None:
    print(f"\n{'=' * _W}")
    print(f"METRIC {num} — {title}")
    print(f"{'─' * _W}")
    print(description)
    print(f"{'─' * _W}")


def _markdown_summary_table(rows: list[tuple[str, str, str]]) -> str:
    lines = [
        "| Metric | Result | Interpretation |",
        "|---|---:|---|",
    ]
    for metric, result, interpretation in rows:
        lines.append(f"| {metric} | {result} | {interpretation} |")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# Utility helpers
# ─────────────────────────────────────────────────────────────────────────────


def bool_rate(values: list[bool]) -> float:
    return sum(values) / len(values) if values else 0.0


def safe_mean(values: list[float]) -> float:
    return mean(values) if values else 0.0


def normalise_text(value: Any) -> str:
    return "" if value is None else str(value).lower()


def contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    text = text.lower()
    return any(k.lower() in text for k in keywords)


def parse_json_object(raw: str) -> dict[str, Any] | None:
    text = re.sub(r"```(?:json)?", "", raw.strip()).replace("```", "").strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return None


def source_chunks_to_text(analyzed: Any, max_chars: int = 6000) -> str:
    chunks = getattr(analyzed, "source_chunks", None) or getattr(analyzed, "chunks", None) or []
    if not chunks:
        return ""

    rendered: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        if isinstance(chunk, str):
            rendered.append(f"[Chunk {i}]\n{chunk}")
        else:
            content = (
                getattr(chunk, "text", None)
                or getattr(chunk, "content", None)
                or getattr(chunk, "page_content", None)
                or str(chunk)
            )
            rendered.append(f"[Chunk {i}]\n{content}")

    return "\n\n".join(rendered)[:max_chars]


# ─────────────────────────────────────────────────────────────────────────────
# Structural validation
# ─────────────────────────────────────────────────────────────────────────────


def check_mindmap(artefact: Any) -> dict[str, bool]:
    mermaid = getattr(artefact, "mermaid_source", "") or ""
    return {
        "has_mindmap_keyword": "mindmap" in mermaid.lower(),
        "has_root_node": bool(re.search(r"root\s*\(+[^)]+\)+", mermaid)),
        "has_child_node": len(mermaid.splitlines()) >= 3,
        "has_why_or_how_annotation": bool(re.search(r"\[(why|how):", mermaid, re.I)),
        "has_no_code_fence": "```" not in mermaid,
    }


def check_concept_card(artefact: Any) -> dict[str, bool]:
    return {field: bool(getattr(artefact, field, None)) for field in CONCEPT_CARD_FIELDS}


def check_mcqs(artefact: Any) -> dict[str, bool]:
    mcqs = artefact or []
    checks: dict[str, bool] = {
        "has_at_least_three_questions": len(mcqs) >= 3,
        "all_have_questions": True,
        "all_have_choices_a_to_d": True,
        "all_have_valid_correct_answer": True,
        "all_have_explanations": True,
    }
    for mcq in mcqs:
        choices = getattr(mcq, "choices", {}) or {}
        correct = getattr(mcq, "correct_answer", None)
        checks["all_have_questions"] &= bool(getattr(mcq, "question", None))
        checks["all_have_choices_a_to_d"] &= set(choices.keys()) == VALID_ANSWERS
        checks["all_have_valid_correct_answer"] &= correct in VALID_ANSWERS
        checks["all_have_explanations"] &= bool(getattr(mcq, "explanation", None))
    return checks


def structural_checks(artefact_type: str, artefact: Any) -> dict[str, bool]:
    match artefact_type:
        case "mindmap":
            return check_mindmap(artefact)
        case "concept_card":
            return check_concept_card(artefact)
        case "mcq":
            return check_mcqs(artefact)
        case "overview" | "schedule" | "progress":
            text = normalise_text(artefact)
            return {
                "non_empty_response": bool(text.strip()),
                "reasonable_length": len(text.strip()) >= 80,
            }
        case _:
            return {"no_structural_check_available": True}


# ─────────────────────────────────────────────────────────────────────────────
# Artefact rendering for judge
# ─────────────────────────────────────────────────────────────────────────────


def artefact_to_text(artefact_type: str, artefact: Any) -> str:
    if artefact is None:
        return ""

    match artefact_type:
        case "mindmap":
            return getattr(artefact, "mermaid_source", "") or str(artefact)

        case "concept_card":
            return (
                f"Concept: {getattr(artefact, 'concept', '')}\n"
                f"Definition: {getattr(artefact, 'definition', '')}\n"
                f"When to use: {getattr(artefact, 'when_to_use', '')}\n"
                f"Key API: {getattr(artefact, 'key_api', '')}\n"
                f"Code example:\n{getattr(artefact, 'code_example', '')}\n"
                f"Pitfall: {getattr(artefact, 'pitfall', '')}"
            )

        case "mcq":
            lines: list[str] = []
            for i, mcq in enumerate(artefact or [], 1):
                choices = getattr(mcq, "choices", {}) or {}
                lines += [
                    f"Q{i}: {getattr(mcq, 'question', '')}",
                    *(f"{letter}. {choices.get(letter, '')}" for letter in "ABCD"),
                    f"Correct: {getattr(mcq, 'correct_answer', '')}",
                    f"Explanation: {getattr(mcq, 'explanation', '')}",
                    "",
                ]
            return "\n".join(lines)

        case _:
            return str(artefact)


# ─────────────────────────────────────────────────────────────────────────────
# LLM-as-judge
# ─────────────────────────────────────────────────────────────────────────────


def _judge_call(prompt: str) -> str:
    """Uses a fixed evaluator model distinct from the StudyMind generation model."""
    from studymind.core.llm_client import StudyMindLLMClient

    if (
        str(getattr(settings, "llm_provider", "")).lower() == JUDGE_PROVIDER.lower()
        and str(getattr(settings, "llm_model", "")).lower() == JUDGE_MODEL.lower()
    ):
        raise RuntimeError(
            f"Generator and evaluator use the same model ({JUDGE_PROVIDER}/{JUDGE_MODEL}). "
            "Change either LLM_PROVIDER/LLM_MODEL in .env or JUDGE_MODEL in this script."
        )

    client = StudyMindLLMClient(
        provider=JUDGE_PROVIDER,
        model_name=JUDGE_MODEL,
    )
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": prompt},
    ]
    response = client.chat(messages, stream=False)
    if isinstance(response, str):
        return response
    return "".join(
        chunk if isinstance(chunk, str) else chunk.get("content", "") for chunk in response
    )


def judge_artefact(case: EvalCase, analyzed: Any, artefact: Any) -> dict[str, Any] | None:
    prompt = (
        f"Framework: PyTorch\nLearner level: Intermediate\n"
        f"User query: {case.query}\n"
        f"Expected topic keywords: {', '.join(case.expected_topic_keywords)}\n\n"
        f"Retrieved context:\n{source_chunks_to_text(analyzed)}\n\n"
        f"Generated artefact:\n{artefact_to_text(case.artefact_type, artefact)}\n\n"
        "Evaluate only the generated artefact. "
        "If retrieved context is empty or insufficient, lower the faithfulness score."
    )
    return parse_json_object(_judge_call(prompt))


# ─────────────────────────────────────────────────────────────────────────────
# Evaluation run
# ─────────────────────────────────────────────────────────────────────────────


def build_session() -> SessionState:
    session = SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.INTERMEDIATE,
        deadline=dt.date(2026, 8, 1),
    )
    try:
        session.update_topics_covered("Tensors")
        session.update_topics_covered("Autograd")
        session.record_mcq_result("Tensors", correct=True)
        session.record_mcq_result("Tensors", correct=False)
        session.record_mcq_result("Autograd", correct=True)
    except Exception:
        pass
    return session


def classify_intent(orchestrator: Any, query: str) -> UserIntent | str | None:
    for method_name in ("_keyword_classify", "_classify_intent", "classify_intent"):
        method = getattr(orchestrator, method_name, None)
        if method is None:
            continue
        try:
            return method(query)
        except TypeError:
            try:
                return method(query, build_session())
            except Exception:
                continue
        except Exception:
            continue
    return None


def generate_for_case(
    case: EvalCase,
    analyzer: AnalyzerAgent,
    generator: GeneratorAgent,
    orchestrator: OrchestratorAgent,
    session: SessionState,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "label": case.label,
        "query": case.query,
        "expected_intent": case.expected_intent,
        "predicted_intent": None,
        "intent_correct": False,
        "expected_in_scope": case.expected_in_scope,
        "actual_in_scope": None,
        "retrieval_keyword_hit": False,
        "retrieval_context_available": False,
        "resolved_topic": None,
        "artefact_type": case.artefact_type,
        "artefact": None,
        "analyzed": None,
        "error": None,
        "task_success": False,
    }

    try:
        record["predicted_intent"] = classify_intent(orchestrator, case.query)
        record["intent_correct"] = record["predicted_intent"] == case.expected_intent
    except Exception as exc:
        record["error"] = f"intent classification failed: {exc}"

    try:
        if case.artefact_type in {"schedule", "progress"}:
            response = orchestrator.run(case.query, session)
            record["artefact"] = response
            record["actual_in_scope"] = True
            record["task_success"] = bool(response)
            return record

        analyzed = analyzer.run(case.query, session, intent=case.expected_intent)
        record["analyzed"] = analyzed
        record["resolved_topic"] = getattr(analyzed, "topic", None)
        record["actual_in_scope"] = bool(getattr(analyzed, "is_in_scope", True))

        context_text = source_chunks_to_text(analyzed)
        record["retrieval_context_available"] = bool(context_text.strip())
        record["retrieval_keyword_hit"] = contains_any(
            context_text + " " + normalise_text(record["resolved_topic"]),
            case.expected_topic_keywords,
        )

        if case.expected_in_scope is False:
            record["task_success"] = record["actual_in_scope"] is False
            return record

        if not record["actual_in_scope"]:
            record["error"] = "unexpected out-of-scope result"
            return record

        match case.artefact_type:
            case "overview":
                record["artefact"] = getattr(analyzed, "summary", None) or str(analyzed)
            case "mindmap":
                record["artefact"] = generator.generate_mindmap(
                    analyzed, level=session.target_level
                )
            case "concept_card":
                record["artefact"] = generator.generate_concept_card(analyzed.topic, analyzed)
            case "mcq":
                record["artefact"] = generator.generate_mcqs(analyzed, session)
            case _:
                record["error"] = f"unknown artefact type: {case.artefact_type}"
                return record

        record["task_success"] = record["artefact"] is not None

    except Exception as exc:
        record["error"] = str(exc)

    return record


def run_evaluation(sections: list[str]) -> None:
    active = set(sections)

    def runs(section: str) -> bool:
        return "all" in active or section in active

    session = build_session()
    analyzer = AnalyzerAgent()
    generator = GeneratorAgent()
    orchestrator = OrchestratorAgent()

    print(f"\n{'=' * _W}")
    print("StudyMind full pipeline evaluation")
    print(f"{'=' * _W}")
    print(f"Generation provider/model : {settings.llm_provider}/{settings.llm_model}")
    print(f"Judge provider/model      : {JUDGE_PROVIDER}/{JUDGE_MODEL}")
    print(f"{'=' * _W}")

    print(f"\nSTEP 1 — Running {len(TEST_CASES)} evaluation cases")
    print(f"{'─' * _W}")

    results: list[dict[str, Any]] = []
    for case in TEST_CASES:
        print(f"\n[{case.label}] {case.query}")
        record = generate_for_case(case, analyzer, generator, orchestrator, session)
        results.append(record)
        print(f"  expected intent  : {case.expected_intent}")
        print(f"  predicted intent : {record['predicted_intent']}")
        print(
            f"  in scope         : expected={record['expected_in_scope']}"
            f"  actual={record['actual_in_scope']}"
        )
        print(f"  task success     : {record['task_success']}")
        if record["error"]:
            print(f"  error            : {record['error']}")

    # ── Precompute values used across sections and the summary table ──────────

    task_success_values = [bool(r["task_success"]) for r in results]
    intent_values = [bool(r["intent_correct"]) for r in results]

    retrieval_rows = [r for r in results if r["artefact_type"] not in {"schedule", "progress"}]
    scope_values = [r["actual_in_scope"] == r["expected_in_scope"] for r in retrieval_rows]
    keyword_values = [
        bool(r["retrieval_keyword_hit"]) for r in retrieval_rows if r["expected_in_scope"] is True
    ]

    # ── Metric 1: End-to-end task success ────────────────────────────────────

    if runs("e2e"):
        _section(
            "1",
            "End-to-end task success rate",
            "Did the pipeline produce a usable artefact for every test case?\n"
            "A case is successful if the artefact is non-None and no exception was raised.\n"
            "Covers the full chain: intent routing → retrieval → generation.",
        )
        for r in results:
            icon = "✓" if r["task_success"] else "✗"
            print(f"  {icon} {r['label']:<28} {r['artefact_type']:<14} {r['error'] or ''}")
        n = sum(task_success_values)
        print(
            f"\n  Rate: {bool_rate(task_success_values):.1%}  ({n}/{len(task_success_values)} "
            f"cases succeeded)"
        )

    # ── Metric 2: Intent classification accuracy ──────────────────────────────

    if runs("intent"):
        _section(
            "2",
            "Intent classification accuracy",
            "Does the Orchestrator route each query to the correct handler?\n"
            "Correct routing is a prerequisite for generating the right artefact type.\n"
            "Low accuracy here is a leading indicator of failures in metrics 1 and 5.",
        )
        for r in results:
            icon = "✓" if r["intent_correct"] else "✗"
            print(
                f"  {icon} {r['query']:<36} "
                f"expected={str(r['expected_intent']):<28} "
                f"predicted={r['predicted_intent']}"
            )
        n = sum(intent_values)
        print(
            f"\n  Rate: {bool_rate(intent_values):.1%}  ({n}/{len(intent_values)} correctly routed)"
        )

    # ── Metric 3: Context quality proxy ───────────────────────────────────────

    if runs("retrieval"):
        _section(
            "3",
            "Retrieval context quality proxy",
            "3a  In-scope detection — was the out-of-scope filter correctly triggered?\n"
            "3b  Keyword-hit proxy — does retrieved context contain at least one expected keyword?"
            "\n"
            "    Lightweight stand-in for precision/recall;\n",
        )
        for r in retrieval_rows:
            icon_scope = "✓" if r["actual_in_scope"] == r["expected_in_scope"] else "✗"
            icon_kw = "✓" if r["retrieval_keyword_hit"] else "✗"
            print(
                f"  {r['label']:<28} scope={icon_scope}  keyword_hit={icon_kw}"
                f"  topic={r['resolved_topic']}"
            )
        print(
            f"\n  3a In-scope detection accuracy : "
            f"{bool_rate(scope_values):.1%}  ({sum(scope_values)}/{len(scope_values)})"
        )
        print(
            f"  3b Context keyword-hit proxy   : "
            f"{bool_rate(keyword_values):.1%}  ({sum(keyword_values)}/{len(keyword_values)})"
        )

    # ── Metric 4: Faithfulness via LLM-as-judge ───────────────────────────────

    judge_scores: list[dict[str, Any]] = []

    if runs("judge"):
        _section(
            "4",
            "Faithfulness / groundedness — LLM-as-judge",
            "An independent judge (OpenAI GPT-4o) scores each artefact 1–5 on four dimensions:\n"
            "  faithfulness          — claims are supported by the retrieved context\n"
            "  factual_accuracy      — PyTorch content is technically correct\n"
            "  pedagogical_value     — supports active learning and recall\n"
            "  level_appropriateness — depth suits an intermediate postgraduate learner\n"
            "Using a different model from the generator avoids same-model self-review bias.",
        )

        _DIMS = ("faithfulness", "factual_accuracy", "pedagogical_value", "level_appropriateness")

        judge_cases = [
            r
            for r in results
            if r["task_success"]
            and r["artefact_type"] in {"overview", "mindmap", "concept_card", "mcq"}
            and r["expected_in_scope"] is True
        ]

        for r in judge_cases:
            case = next(c for c in TEST_CASES if c.label == r["label"])
            try:
                scores = judge_artefact(case, r["analyzed"], r["artefact"])
            except Exception as exc:
                print(f"  ✗ {r['label']:<28} judge failed: {exc}")
                continue

            if not scores:
                print(f"  ✗ {r['label']:<28} judge response unparseable")
                continue

            scores["label"] = r["label"]
            judge_scores.append(scores)

            avg = safe_mean([float(scores[d]) for d in _DIMS if d in scores])
            print(
                f"  {r['label']:<28} "
                f"faith={scores.get('faithfulness')}  "
                f"fact={scores.get('factual_accuracy')}  "
                f"ped={scores.get('pedagogical_value')}  "
                f"level={scores.get('level_appropriateness')}  "
                f"avg={avg:.2f}/5"
            )
            print(f"    reasoning: {scores.get('reasoning', '')}")
            if unsupported := scores.get("unsupported_claims") or []:
                print(f"    unsupported claims: {unsupported}")

        if judge_scores:
            faith_vals = [float(s["faithfulness"]) for s in judge_scores if "faithfulness" in s]
            print(f"\n  Average faithfulness: {safe_mean(faith_vals):.2f}/5")

    # ── Metric 5: Artefact validity rate ─────────────────────────────────────

    structural_rows: list[dict[str, Any]] = []

    if runs("structural"):
        _section(
            "5",
            "Artefact validity rate",
            "Do artefacts satisfy the expected structural constraints?\n"
            "  Mind maps    : has 'mindmap' keyword, root node, child nodes, [why/how] annotations"
            "\n"
            "  Concept cards: all five sections populated (definition, when_to_use, key_api, …)\n"
            "  MCQs         : ≥ 3 questions, each with A–D choices and a valid correct answer\n"
            "  Overviews / schedules: non-empty and ≥ 80 characters",
        )

        valid_results = [r for r in results if r["task_success"] and r["artefact_type"] != "oos"]
        for r in valid_results:
            checks = structural_checks(r["artefact_type"], r["artefact"])
            rate = bool_rate(list(checks.values()))
            structural_rows.append(
                {
                    "label": r["label"],
                    "artefact_type": r["artefact_type"],
                    "pass_rate": rate,
                }
            )
            print(f"\n  {r['label']} ({r['artefact_type']}) — validity {rate:.1%}")
            for key, val in checks.items():
                print(f"    {'✓' if val else '✗'} {key}")

        if structural_rows:
            avg = safe_mean([row["pass_rate"] for row in structural_rows])
            print(f"\n  Overall artefact validity rate: {avg:.1%}")

    # ── Markdown summary table for report ────────────────────────────────────

    faith_avg = (
        safe_mean([float(s["faithfulness"]) for s in judge_scores if "faithfulness" in s])
        if judge_scores
        else None
    )

    struct_avg = safe_mean([r["pass_rate"] for r in structural_rows]) if structural_rows else None

    e2e_rate = bool_rate(task_success_values)
    intent_rate = bool_rate(intent_values)
    scope_rate = bool_rate(scope_values)
    keyword_rate = bool_rate(keyword_values)

    markdown_rows = [
        (
            "End-to-end task success",
            f"{e2e_rate:.1%}",
            "Most core flows succeeded, but MCQ generation exposed an Analyzer schema mismatch.",
        ),
        (
            "Intent classification accuracy",
            f"{intent_rate:.1%}",
            "Routing is mostly reliable; progress-check phrasing needs broader keyword coverage.",
        ),
        (
            "In-scope detection accuracy",
            f"{scope_rate:.1%}",
            "Scope filtering requires better calibration.",
        ),
        (
            "Context keyword-hit proxy",
            f"{keyword_rate:.1%}",
            "Retrieved context often contains expected terms, but this is only a proxy "
            "for true relevance.",
        ),
        (
            "Faithfulness",
            f"{faith_avg:.2f} / 5" if faith_avg is not None else "not run",
            "Some artefacts are well grounded, but topic drift remains a risk.",
        ),
        (
            "Artefact validity rate",
            f"{struct_avg:.1%}" if struct_avg is not None else "not run",
            "Structural output validation is robust for successfully generated artefacts.",
        ),
    ]
    # metric summary
    markdown_table = _markdown_summary_table(markdown_rows)

    print(f"\n{'=' * _W}")
    print("MARKDOWN TABLE FOR REPORT")
    print(f"{'=' * _W}")
    print(markdown_table)
    print(markdown_table)

    summary_rows = [
        (
            "1",
            "End-to-end task success",
            f"{bool_rate(task_success_values):.1%}",
            f"{sum(task_success_values)}/{len(task_success_values)} cases produced an artefact",
        ),
        (
            "2",
            "Intent classification",
            f"{bool_rate(intent_values):.1%}",
            f"{sum(intent_values)}/{len(intent_values)} queries correctly routed",
        ),
        (
            "3a",
            "In-scope detection",
            f"{bool_rate(scope_values):.1%}",
            f"{sum(scope_values)}/{len(scope_values)} scope flags correct",
        ),
        (
            "3b",
            "Context keyword-hit proxy",
            f"{bool_rate(keyword_values):.1%}",
            f"{sum(keyword_values)}/{len(keyword_values)} contexts contain expected keywords",
        ),
        (
            "4",
            "Faithfulness (LLM judge, /5)",
            f"{faith_avg:.2f}" if faith_avg is not None else "not run",
            "avg faithfulness score" if faith_avg is not None else "run with 'judge' section",
        ),
        (
            "5",
            "Artefact validity rate",
            f"{struct_avg:.1%}" if struct_avg is not None else "not run",
            "structural checks pass rate"
            if struct_avg is not None
            else "run with 'structural' section",
        ),
    ]

    col = (4, 30, 10, 42)
    sep = f"  {'─' * col[0]}  {'─' * col[1]}  {'─' * col[2]}  {'─' * col[3]}"

    print(f"\n{'=' * _W}")
    print("SUMMARY — Top 5 pipeline metrics")
    print(f"{'=' * _W}")
    print(f"  {'#':<{col[0]}}  {'Metric':<{col[1]}}  {'Score':>{col[2]}}  {'Notes':<{col[3]}}")
    print(sep)
    for num, metric, score, notes in summary_rows:
        print(f"  {num:<{col[0]}}  {metric:<{col[1]}}  {score:>{col[2]}}  {notes:<{col[3]}}")
    print(sep)
    print("\nDone.")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Evaluate the StudyMind full agentic pipeline.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Sections:\n"
            "  all         Run all metrics\n"
            "  e2e         End-to-end task success\n"
            "  intent      Intent classification accuracy\n"
            "  retrieval   In-scope detection and context keyword-hit proxy\n"
            "  judge       Faithfulness / groundedness via LLM-as-judge\n"
            "  structural  Artefact validity checks\n\n"
            "Examples:\n"
            "  python -m scripts.evaluate_pipeline\n"
            "  python -m scripts.evaluate_pipeline structural\n"
            "  python -m scripts.evaluate_pipeline intent retrieval structural\n"
            "  python -m scripts.evaluate_pipeline judge\n"
        ),
    )
    parser.add_argument(
        "sections",
        nargs="*",
        default=["all"],
        metavar="{all,e2e,intent,retrieval,judge,structural}",
        help="Sections to run.",
    )
    args = parser.parse_args()

    valid = {"all", "e2e", "intent", "retrieval", "judge", "structural"}
    if unknown := set(args.sections) - valid:
        raise SystemExit(f"Unknown section(s): {', '.join(sorted(unknown))}")

    run_evaluation(args.sections)
