"""
StudyMind — Artefact Quality Evaluation

Usage:
    python -m scripts.evaluate
    python -m scripts.evaluate structural
    python -m scripts.evaluate judge
    python -m scripts.evaluate retrieval
"""

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

os.chdir(ROOT)
sys.path.insert(0, str(SRC))

from studymind.agents.analyzer import AnalyzerAgent  # noqa: E402
from studymind.agents.generator import GeneratorAgent, _llm_call  # noqa: E402
from studymind.core.schemas import ProficiencyLevel, UserIntent  # noqa: E402
from studymind.core.session_state import SessionState  # noqa: E402

TEST_CASES = [
    ("mindmap for autograd", UserIntent.GENERATE_MINDMAP, "mindmap", "Autograd"),
    ("mindmap for nn.Module", UserIntent.GENERATE_MINDMAP, "mindmap", "nn.Module"),
    ("explain autograd", UserIntent.EXPLAIN_CONCEPT, "concept_card", "Autograd"),
    ("explain DataLoader", UserIntent.EXPLAIN_CONCEPT, "concept_card", "DataLoader"),
    ("quiz me on tensors", UserIntent.GET_OVERVIEW, "mcq", "Tensors"),
    ("quiz me on autograd", UserIntent.GET_OVERVIEW, "mcq", "Autograd"),
    ("explain React hooks", UserIntent.EXPLAIN_CONCEPT, "oos", "React (OOS)"),
]

JUDGE_SYSTEM = """\
You are an expert evaluator of AI-generated educational content for postgraduate students.
Score the provided learning artefact on exactly four dimensions using an integer 1-5:
  1=very poor  2=poor  3=acceptable  4=good  5=excellent

Dimensions:
  factual_accuracy      - Is the technical content correct for PyTorch?
  pedagogical_value     - Does it actively engage the learner and support recall?
  level_appropriateness - Is the depth right for an intermediate learner?
  structural_quality    - Is it well-organised, complete, and clearly formatted?

Respond with ONLY valid JSON, no prose, no fences:
{
  "factual_accuracy": <int>,
  "pedagogical_value": <int>,
  "level_appropriateness": <int>,
  "structural_quality": <int>,
  "reasoning": "<one sentence>"
}
"""

CONCEPT_CARD_FIELDS = ("definition", "when_to_use", "key_api", "code_example", "pitfall")
VALID_ANSWERS = {"A", "B", "C", "D"}


def check_mindmap(a) -> dict:
    from studymind.agents.generator import _validate_mermaid

    return {
        "has_mindmap_keyword": "mindmap" in a.mermaid_source,
        "has_root_node": bool(re.search(r"root\s*\(+[^)]+\)+", a.mermaid_source)),
        "has_why_or_how": bool(re.search(r"\[(why|how):", a.mermaid_source, re.I)),
        "passes_validator": _validate_mermaid(a.mermaid_source),
    }


def check_concept_card(c) -> dict:
    return {f: bool(getattr(c, f, None)) for f in CONCEPT_CARD_FIELDS}


def check_mcqs(mcqs) -> dict:
    issues = []
    for i, m in enumerate(mcqs):
        if set(m.choices.keys()) != VALID_ANSWERS:
            issues.append(f"Q{i + 1}: bad choices")
        if m.correct_answer not in VALID_ANSWERS:
            issues.append(f"Q{i + 1}: bad answer")
        if not m.explanation:
            issues.append(f"Q{i + 1}: no explanation")
    return {"count": len(mcqs), "all_valid": not issues, "issues": issues or "none"}


def pass_rate(checks: dict) -> float:
    bools = [v for v in checks.values() if isinstance(v, bool)]
    return sum(bools) / len(bools) if bools else 1.0


def artefact_to_text(atype, a, topic) -> str:
    if atype == "mindmap":
        return f"MERMAID MIND MAP (topic: {a.topic}):\n{a.mermaid_source}"

    if atype == "concept_card":
        return (
            f"CONCEPT CARD (concept: {a.concept}):\n"
            f"Definition: {a.definition}\nWhen to Use: {a.when_to_use}\n"
            f"Key API: {a.key_api}\nCode:\n{a.code_example}\nPitfall: {a.pitfall}"
        )

    if atype == "mcq":
        lines = [f"MCQ SET (topic: {topic}, {len(a)} questions)"]
        for i, m in enumerate(a, 1):
            lines.append(f"Q{i}: {m.question}")
            lines.extend(f"  {letter}) {text}" for letter, text in m.choices.items())
            lines.append(f"  Correct: {m.correct_answer} | {m.explanation}")
        return "\n".join(lines)

    return ""


def parse_judge(raw: str) -> dict | None:
    text = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`")
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None

    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return None


def main(sections: list[str]):
    session = SessionState(
        framework="PyTorch",
        target_level=ProficiencyLevel.INTERMEDIATE,
        deadline=datetime.date(2026, 8, 1),
    )
    analyzer = AnalyzerAgent()
    generator = GeneratorAgent()

    # Step 1 — generate artefacts (gpt-4o-mini)
    print("\n" + "=" * 60 + "\n  STEP 1 — Generating artefacts (gpt-4o-mini)\n" + "=" * 60)
    results = []
    for query, intent, atype, label in TEST_CASES:
        print(f'\n  [{label}]  "{query}"')
        analysed = analyzer.run(query, session, intent=intent)
        print(f"    topic: {analysed.topic}  |  in_scope: {analysed.is_in_scope}")
        rec = dict(
            label=label,
            query=query,
            artefact_type=atype,
            resolved_topic=analysed.topic,
            is_in_scope=analysed.is_in_scope,
            artefact=None,
            error=None,
        )
        if atype == "oos" or not analysed.is_in_scope:
            if not analysed.is_in_scope and atype != "oos":
                rec["error"] = "out-of-scope"
                print("    ⚠️  out-of-scope — skipping")
            results.append(rec)
            continue
        try:
            if atype == "mindmap":
                rec["artefact"] = generator.generate_mindmap(analysed, level=session.target_level)
            elif atype == "concept_card":
                rec["artefact"] = generator.generate_concept_card(query, analysed)
            elif atype == "mcq":
                rec["artefact"] = generator.generate_mcqs(analysed, session)
            print("    ✓ generated")
        except Exception as e:
            rec["error"] = str(e)
            print(f"    ❌ {e}")
        results.append(rec)

    # Step 2 — structural validation (no LLM)
    structural_scores = []
    if any(s in sections for s in ("structural", "all")):
        print("\n" + "=" * 60 + "\n  STEP 2 — Structural validation\n" + "=" * 60)
        for r in results:
            if r["artefact"] is None or r["artefact_type"] == "oos":
                continue
            checks = (
                check_mindmap(r["artefact"])
                if r["artefact_type"] == "mindmap"
                else check_concept_card(r["artefact"])
                if r["artefact_type"] == "concept_card"
                else check_mcqs(r["artefact"])
            )
            pr = pass_rate(checks)
            structural_scores.append(
                {"label": r["label"], "type": r["artefact_type"], "pass_rate": pr}
            )
            print(f"\n  {r['label']} ({r['artefact_type']}) — pass rate: {pr:.0%}")
            for k, v in checks.items():
                icon = {True: "✓", False: "✗"}.get(v, "—")
                print(f"    {icon}  {k}: {v}")
        if structural_scores:
            avg = sum(s["pass_rate"] for s in structural_scores) / len(structural_scores)
            print(f"\n  Overall structural pass rate: {avg:.0%}")

    # Step 3 — LLM-as-judge (gpt-4o — stronger model, cross-evaluation)
    judge_scores = []
    if any(s in sections for s in ("judge", "all")):
        os.environ["LLM_MODEL"] = "gpt-4o"  # switch to stronger judge
        print(
            "\n"
            + "=" * 60
            + "\n  STEP 3 — LLM-as-judge via gpt-4o (1-5 per dimension)\n"
            + "=" * 60
        )
        DIMS = [
            "factual_accuracy",
            "pedagogical_value",
            "level_appropriateness",
            "structural_quality",
        ]
        for r in results:
            if r["artefact"] is None or r["artefact_type"] == "oos":
                continue
            prompt = "Learner proficiency: INTERMEDIATE\nFramework: PyTorch\n\n" + artefact_to_text(
                r["artefact_type"], r["artefact"], r["resolved_topic"]
            )
            raw = _llm_call(prompt, system=JUDGE_SYSTEM, temperature=0.0)
            scores = parse_judge(raw)
            if scores:
                avg = sum(scores[d] for d in DIMS) / 4
                scores.update(label=r["label"], type=r["artefact_type"], average=round(avg, 2))
                judge_scores.append(scores)
                print(
                    f"  {r['label']:<22} FA={scores['factual_accuracy']} "
                    f"PV={scores['pedagogical_value']} "
                    f"LA={scores['level_appropriateness']} "
                    f"SQ={scores['structural_quality']} "
                    f"avg={avg:.1f}  {scores.get('reasoning', '')}"
                )
            else:
                print(f"  {r['label']:<22} ⚠️  could not parse judge response")
        os.environ["LLM_MODEL"] = "gpt-4o-mini"  # restore

    # Step 4 — retrieval sanity
    retrieval_rows = []
    if any(s in sections for s in ("retrieval", "all")):
        print("\n" + "=" * 60 + "\n  STEP 4 — Retrieval sanity\n" + "=" * 60)
        for r in results:
            expected = r["artefact_type"] != "oos"
            actual = r["is_in_scope"]
            correct = actual == expected
            retrieval_rows.append(
                dict(query=r["query"], expected=expected, actual=actual, correct=correct)
            )
            print(
                f"  {'✓' if correct else '✗'}  {r['query']:<42} "
                f"expected={expected}  actual={actual}"
            )
        acc = sum(r["correct"] for r in retrieval_rows) / len(retrieval_rows)
        print(
            f"\n  In-scope detection accuracy: {acc:.0%} "
            f"({sum(r['correct'] for r in retrieval_rows)}/{len(retrieval_rows)})"
        )

    # Summary table
    print("\n" + "=" * 60 + "\n  SUMMARY\n" + "=" * 60)
    DIMS = ["factual_accuracy", "pedagogical_value", "level_appropriateness", "structural_quality"]
    struct_by = {}
    for s in structural_scores:
        struct_by.setdefault(s["type"], []).append(s["pass_rate"])
    judge_by = {}
    for s in judge_scores:
        judge_by.setdefault(s["type"], []).append(s)

    def da(rows, d):
        v = [r[d] for r in rows if d in r]
        return f"{sum(v) / len(v):.1f}" if v else "—"

    print(
        f"\n  {'Artefact':<16} {'Struct%':>8} {'FA':>6} {'PV':>6} {'LA':>6} {'SQ':>6} {'Mean':>8}"
    )
    print(f"  {'-' * 58}")
    for atype, name in [("mindmap", "Mind map"), ("concept_card", "Concept card"), ("mcq", "MCQs")]:
        sp = f"{sum(struct_by.get(atype, [0])) / max(len(struct_by.get(atype, [1])), 1):.0%}"
        jr = judge_by.get(atype, [])
        mean = f"{sum(s['average'] for s in jr) / len(jr):.1f}" if jr else "—"
        print(
            f"  {name:<16} {sp:>8} {da(jr, 'factual_accuracy'):>6} "
            f"{da(jr, 'pedagogical_value'):>6} {da(jr, 'level_appropriateness'):>6} "
            f"{da(jr, 'structural_quality'):>6} {mean + '/5':>8}"
        )
    if retrieval_rows:
        acc = sum(r["correct"] for r in retrieval_rows) / len(retrieval_rows)
        print(f"  {'Retrieval':<16} {acc:.0%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sections", nargs="*", default=["all"])
    args = parser.parse_args()
    main(args.sections)
