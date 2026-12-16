#!/usr/bin/env python3
"""Run Step 6.28 source-reliability / corroboration evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.reliability import run_reliability_file


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases", type=Path, default=Path("data/benchmark/cases.jsonl")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/reliability_results.json")
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=None,
        help="optional graph verigraph.sqlite for the empirical source profile",
    )
    args = parser.parse_args()
    results = run_reliability_file(
        args.cases, args.output, database_path=args.database
    )
    summary = {
        scenario: {
            name: {
                "exact_accuracy": values["exact_accuracy"],
                "human_routing_rate": values["human_routing_rate"],
                "auto_harmful_rate": values["auto_harmful_rate"],
            }
            for name, values in data["methods"].items()
        }
        for scenario, data in results["scenarios"].items()
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
