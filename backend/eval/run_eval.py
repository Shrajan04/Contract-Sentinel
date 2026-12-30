"""Run the pipeline on every contract in a folder and report real numbers.

From backend/:
  uv run python eval/run_eval.py --list-clauses              # print clauses to label (no LLM calls)
  uv run python eval/run_eval.py --policy sample_policy_northwind

eval/expected.json is written by hand. Keys are file names, values list every clause
that SHOULD be flagged, by clause number ("4.1") or by heading ("Late Payment"):
  {"sample_contract_msa.pdf": ["4.1", "Limitation of Liability"]}
Use [] for a contract with no violations.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agent import nodes  # noqa: E402
from app.agent.graph import build_graph  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Contract, Policy  # noqa: E402
from app.services.chunker import split_into_clauses  # noqa: E402
from app.services.extract import extract_text  # noqa: E402

HERE = Path(__file__).resolve().parent
SUFFIXES = {".pdf", ".docx", ".txt"}
REJECTION = re.compile(r"attempt \d+ \([^)]*\): (?!llm error)")   # answer received but refused


def _norm(value: str) -> str:
    return " ".join(value.lower().split()).rstrip(".")


def matches(label: str, heading: str | None, text: str) -> bool:
    number = re.match(r"^\s*(?:(?:Section|Article|Clause)\s+)?(\d+(?:\.\d+)*)", text)
    return _norm(label) == _norm(heading or "") or bool(number and number.group(1) == label.strip().rstrip("."))


def score(clauses: list[tuple[str | None, str]], flagged: set[int], labels: list[str]):
    """Return (true positives, false positives, false negatives, labels matching no clause)."""
    expected: set[int] = set()
    unknown = []
    for label in labels:
        hits = [i for i, (h, t) in enumerate(clauses) if matches(label, h, t)]
        expected.update(hits)
        if not hits:
            unknown.append(label)
    return len(flagged & expected), len(flagged - expected), len(expected - flagged) + len(unknown), unknown


def _ratio(a: int, b: int) -> str:
    return f"{a / b:.1%} ({a}/{b})" if b else "n/a"


def _policy_id(name_or_id: str) -> str:
    with SessionLocal() as db:
        for p in db.scalars(select(Policy).order_by(Policy.created_at.desc())):
            if name_or_id in (str(p.id), p.name):
                return str(p.id)
    sys.exit(f"Policy {name_or_id!r} not found. Upload it first.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contracts", default=HERE / "contracts", type=Path)
    ap.add_argument("--expected", default=HERE / "expected.json", type=Path)
    ap.add_argument("--policy", help="policy name or id")
    ap.add_argument("--list-clauses", action="store_true")
    args = ap.parse_args()

    files = sorted(p for p in args.contracts.iterdir() if p.suffix.lower() in SUFFIXES)
    if not files:
        sys.exit(f"Put contracts in {args.contracts}")

    if args.list_clauses:
        for path in files:
            print(f"\n== {path.name}")
            for c in split_into_clauses(extract_text(str(path))):
                print(f"  [{c.heading}] {' '.join(c.text.split())[:110]}")
        return
    if not args.policy:
        sys.exit("--policy is required")

    policy_id = _policy_id(args.policy)
    expected = json.loads(args.expected.read_text(encoding="utf-8")) if args.expected.exists() else {}

    # record every guardrail result without changing what the pipeline does
    results: list[tuple[str, object]] = []
    real_assess = nodes.safe_assess

    def recording_assess(clause_text, policy_texts):
        res = real_assess(clause_text, policy_texts)
        results.append((clause_text, res))
        return res

    nodes.safe_assess = recording_assess

    rows, totals = [], {"clauses": 0, "findings": 0, "blocked": 0, "rejected": 0, "errors": 0}
    seconds, tp, fp, fn, labelled, failed = 0.0, 0, 0, 0, 0, 0

    for path in files:
        results.clear()
        graph = build_graph(InMemorySaver())
        config = {"configurable": {"thread_id": path.name}}
        start = time.perf_counter()
        try:
            graph.invoke({"file_path": str(path.resolve()), "policy_id": policy_id}, config)
        except Exception as e:
            print(f"{path.name} FAILED: {e!r}", file=sys.stderr)
            failed += 1
            continue
        finally:
            # eval runs should not stay in the contracts table
            contract_id = graph.get_state(config).values.get("contract_id")
            if contract_id:
                with SessionLocal() as db:
                    row = db.get(Contract, nodes.uuid.UUID(contract_id))
                    if row:
                        db.delete(row)
                        db.commit()
        took = time.perf_counter() - start

        chunks = split_into_clauses(extract_text(str(path)))
        # results arrive in any order and headings are skipped, so match on the clause text
        flagged_texts = {text for text, r in results if r.blocked or not r.assessment.compliant}
        flagged = {i for i, c in enumerate(chunks) if c.text in flagged_texts}
        counts = {
            "clauses": len(results),
            "findings": len(flagged),
            "blocked": sum(r.blocked for _, r in results),
            "rejected": sum(bool(REJECTION.search(f)) for _, r in results for f in r.flags),
            "errors": sum("llm error" in f for _, r in results for f in r.flags),
        }
        for key, value in counts.items():
            totals[key] += value
        seconds += took
        if path.name in expected:
            t, p, n, unknown = score([(c.heading, c.text) for c in chunks], flagged, expected[path.name])
            tp, fp, fn, labelled = tp + t, fp + p, fn + n, labelled + 1
            if unknown:
                print(f"{path.name}: labels matching no clause (counted as missed): {unknown}", file=sys.stderr)
        rows.append(f"| {path.name} | {counts['clauses']} | {counts['findings']} | {counts['blocked']} "
                    f"| {counts['rejected']} | {took:.0f} |")

    done = len(rows)
    report = [
        "| Contract | Clauses | Findings | Blocked for manual review | Rejected model answers | Seconds |",
        "|---|---|---|---|---|---|", *rows, "",
        "| Metric | Value |", "|---|---|",
        f"| Contracts processed | {done} (failed: {failed}) |",
        f"| Clauses analysed | {totals['clauses']} |",
        f"| Findings flagged | {totals['findings']} |",
        f"| Blocked for manual review | {totals['blocked']} |",
        f"| Guardrail rejections of model answers | {totals['rejected']} |",
        f"| LLM call errors | {totals['errors']} |",
        f"| Seconds per contract | {seconds / done:.0f} |" if done else "| Seconds per contract | n/a |",
        f"| Precision ({labelled} labelled) | {_ratio(tp, tp + fp)} |",
        f"| Recall ({labelled} labelled) | {_ratio(tp, tp + fn)} |",
        "",
        "Heading-only clauses are skipped and not counted as analysed.",
    ]
    text = "\n".join(report)
    print(text)
    (HERE / "results.md").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
