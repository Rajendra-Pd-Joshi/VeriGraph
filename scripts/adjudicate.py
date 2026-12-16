#!/usr/bin/env python3
"""Adjudication CLI (Step 6.25).

  assign  build blind assignment sheets + status report (no labels invented)
  merge   import filled sheets, report agreement/coverage, optionally write
          adjudicated cases JSONL

Examples:
  PYTHONPATH=src python scripts/adjudicate.py assign \
      --adjudicators adjudicator_a,adjudicator_b --overlap 0.3
  PYTHONPATH=src python scripts/adjudicate.py merge \
      --sheets data/adjudication/assignment_adjudicator_a.csv \
               data/adjudication/assignment_adjudicator_b.csv \
      --out-cases data/natural_conflicts/cases_adjudicated.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.adjudication import (  # noqa: E402
    apply_final_labels,
    import_labels,
    load_cases,
    make_assignments,
    merge_labels,
    write_assignment_sheet,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "data/natural_conflicts/cases.jsonl"


def cmd_assign(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    adjudicators = [a.strip() for a in args.adjudicators.split(",") if a.strip()]
    plan = make_assignments(cases, adjudicators, overlap_fraction=args.overlap)
    sheets = [
        write_assignment_sheet(
            cases,
            plan["assignments"][a],
            a,
            args.out_dir / f"assignment_{a}.csv",
        )
        for a in adjudicators
    ]
    # Status with zero human labels: coverage 0, no accuracy claimable.
    status = merge_labels(cases, [])
    report = {
        "step": "6.25",
        "cases": len(cases),
        "adjudicators": adjudicators,
        "overlap_fraction": args.overlap,
        "overlap_cases": plan["overlap_cases"],
        "overlap_by_category": plan["overlap_by_category"],
        "load": plan["load"],
        "sheets": [
            {**s, "path": str(Path(s["path"]).relative_to(ROOT))}
            for s in sheets
        ],
        "labelled": status["final_labelled"],
        "labelled_fraction": status["labelled_fraction"],
        "accuracy_claimable": status["accuracy_claimable"],
        "limitations": status["limitations"]
        + ["Assignment sheets are blank; no human labels exist yet."],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def cmd_merge(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    imported = import_labels(args.sheets, cases)
    if imported["errors"]:
        print(json.dumps(imported, indent=2, sort_keys=True))
        return 1
    resolutions = (
        json.loads(args.resolutions.read_text(encoding="utf-8"))
        if args.resolutions
        else None
    )
    merged = merge_labels(
        cases,
        imported["records"],
        resolutions=resolutions,
        finalize_unresolved_as_contested=args.finalize_contested,
    )
    summary = {k: v for k, v in merged.items() if k != "final"}
    summary["blank_rows"] = imported["blank_rows"]
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.out_cases:
        labelled = apply_final_labels(cases, merged)
        args.out_cases.parent.mkdir(parents=True, exist_ok=True)
        args.out_cases.write_text(
            "".join(
                json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n"
                for c in labelled
            ),
            encoding="utf-8",
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    assign = sub.add_parser("assign")
    assign.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    assign.add_argument("--adjudicators", default="adjudicator_a,adjudicator_b")
    assign.add_argument("--overlap", type=float, default=0.3)
    assign.add_argument(
        "--out-dir", type=Path, default=ROOT / "data/adjudication"
    )
    assign.add_argument(
        "--report", type=Path, default=ROOT / "reports/adjudication_status.json"
    )
    assign.set_defaults(func=cmd_assign)

    merge = sub.add_parser("merge")
    merge.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    merge.add_argument("--sheets", type=Path, nargs="+", required=True)
    merge.add_argument("--resolutions", type=Path)
    merge.add_argument("--finalize-contested", action="store_true")
    merge.add_argument("--out-cases", type=Path)
    merge.set_defaults(func=cmd_merge)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
