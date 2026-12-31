"""Benchmark runner.

    python -m evaluation.run --label after            # retrieval + LLM answers
    python -m evaluation.run --label x --no-llm       # retrieval only, no API calls

Retrieval is measured on the source lines actually handed to the model.
Answers are graded by hand against dataset.json and stored in grades.json.
"""

import argparse
import json
import statistics
import subprocess
import time
from pathlib import Path

from graphdb.builder import build_graph
from investigation import workflow as workflow_module
from retrieval.chunker import build_chunks

HERE = Path(__file__).resolve().parent
CLONES = HERE.parent / "data" / "benchmark"


def checkout(name: str, spec: dict) -> Path:
    target = CLONES / name
    if not target.exists():
        CLONES.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", spec["url"], str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "checkout", "--quiet", spec["commit"]], check=True)
    return target


def seen_lines(evidence) -> dict[str, set[int]]:
    seen: dict[str, set[int]] = {}
    for item in evidence:
        length = len(item.excerpt.split("\n"))
        last = min(item.end_line, item.start_line + length - 1)
        seen.setdefault(item.path, set()).update(range(item.start_line, last + 1))
    return seen


def score_retrieval(evidence, gold) -> dict:
    seen = seen_lines(evidence)
    spans, covered, total = 0, 0, 0
    for path, first, last in gold:
        hit = len(seen.get(path, set()) & set(range(first, last + 1)))
        covered += hit
        total += last - first + 1
        spans += hit >= (last - first + 1) * 0.6
    rank = next(
        (
            position
            for position, item in enumerate(evidence, start=1)
            if any(item.path == p and item.start_line <= last and item.end_line >= first for p, first, last in gold)
        ),
        None,
    )
    gold_files = {path for path, _, _ in gold}
    return {
        "line_recall": covered / total,
        "span_recall": spans / len(gold),
        "file_recall": len(gold_files & set(seen)) / len(gold_files),
        "reciprocal_rank": 1 / rank if rank else 0.0,
        "context_chars": sum(len(item.excerpt) for item in evidence),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--pause", type=float, default=45, help="seconds between LLM calls (rate limits)")
    parser.add_argument("--only", nargs="*", help="question ids to (re)run")
    args = parser.parse_args()

    if args.no_llm:
        workflow_module.generate_grounded_report = lambda *a, **k: None

    dataset = json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))
    output = HERE / "results" / f"{args.label}.json"
    output.parent.mkdir(exist_ok=True)
    rows = {}
    if args.only and output.exists():
        rows = {row["id"]: row for row in json.loads(output.read_text(encoding="utf-8"))["rows"]}

    indexes = {}
    for case in dataset["questions"]:
        if args.only and case["id"] not in args.only:
            continue
        name = case["repo"]
        if name not in indexes:
            root = checkout(name, dataset["repos"][name])
            commit = dataset["repos"][name]["commit"]
            graph, _ = build_graph(root, commit)
            indexes[name] = (root, commit, graph, build_chunks(root, commit, name))
        root, commit, graph, chunks = indexes[name]

        started = time.time()
        report = workflow_module.InvestigationWorkflow(graph, chunks, commit, name, str(root)).investigate(
            name, case["question"]
        )
        row = {
            "id": case["id"],
            "seconds": round(time.time() - started, 1),
            **score_retrieval(report.evidence, case["gold"]),
            "evidence": [f"{e.path}:{e.start_line}-{e.end_line} {e.symbol or ''}".strip() for e in report.evidence],
        }
        if not args.no_llm:
            row.update(
                verdict=report.final_verdict,
                verdict_ok=report.final_verdict in case["verdicts"],
                confidence=report.confidence,
                explanation=report.explanation,
                summary=report.summary,
                hypotheses=[h.claim for h in report.root_cause_hypotheses],
                warnings=report.warnings,
            )
        rows[case["id"]] = row
        print(
            f"{case['id']:4} lines={row['line_recall']:.2f} spans={row['span_recall']:.2f} "
            f"rr={row['reciprocal_rank']:.2f} {row['seconds']}s {row.get('verdict', '')}",
            flush=True,
        )
        ordered = sorted(rows.values(), key=lambda r: int(r["id"][1:]))
        output.write_text(json.dumps({"label": args.label, "rows": ordered}, indent=1), encoding="utf-8")
        if not args.no_llm:
            time.sleep(args.pause)

    values = list(rows.values())
    for key in ("line_recall", "span_recall", "file_recall", "reciprocal_rank", "context_chars", "seconds"):
        print(f"mean {key}: {statistics.mean(r[key] for r in values):.3f}")
    if not args.no_llm:
        print(f"verdicts correct: {sum(r['verdict_ok'] for r in values)}/{len(values)}")


if __name__ == "__main__":
    main()
