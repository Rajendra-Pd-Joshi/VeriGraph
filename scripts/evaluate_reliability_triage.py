#!/usr/bin/env python3
"""Run Step 6.29 reliability triage over natural conflicts + downstream QA.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/evaluate_reliability_triage.py \
        --database data/snapshots/<snapshot>/graph/verigraph.sqlite
Without --database, uniform source weights are used and downstream QA
is skipped.  No adjudication labels are read or invented.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.reliability_triage import run_triage_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases", type=Path, default=Path("data/natural_conflicts/cases.jsonl")
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/reliability_triage_results.json"),
    )
    parser.add_argument("--database", type=Path, default=None)
    args = parser.parse_args()
    results = run_triage_file(
        args.cases, args.output, database_path=args.database
    )
    summary = {
        "cases": results["cases"],
        "accuracy_claimable": results["accuracy_claimable"],
        "bands": results["triage"]["bands"],
        "ablations": results["ablations"],
        "leave_one_source_out": {
            key: results["leave_one_source_out"][key]
            for key in ("trials", "band_flip_rate", "leader_flip_rate")
        },
    }
    if "downstream_qa" in results:
        summary["downstream_qa"] = results["downstream_qa"]
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
