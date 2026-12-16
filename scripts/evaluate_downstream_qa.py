"""Evaluate downstream QA / source attribution over the assertion store.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/evaluate_downstream_qa.py \
        --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
        --out reports/downstream_qa_results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.downstream_qa import write_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument(
        "--out", default=Path("reports/downstream_qa_results.json"), type=Path
    )
    parser.add_argument("--per-type-cap", type=int, default=200)
    parser.add_argument("--contested-cap", type=int, default=200)
    args = parser.parse_args()
    report = write_report(
        args.db,
        args.out,
        per_type_cap=args.per_type_cap,
        contested_cap=args.contested_cap,
    )
    summary = {
        "questions": report["questions"],
        "gold_behaviours": report["gold_behaviours"],
        "strategies": {
            name: {
                key: values[key]
                for key in (
                    "behaviour_accuracy",
                    "exact_accuracy",
                    "unsupported_claim_rate",
                    "citation_coverage",
                    "mean_source_set_recall",
                )
            }
            for name, values in report["strategies"].items()
        },
        "leave_one_source_out": report["leave_one_source_out"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
