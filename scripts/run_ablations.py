#!/usr/bin/env python3
"""Run VeriGraph component ablations on the controlled benchmark."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.ablations import run_ablations_file


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases", type=Path, default=Path("data/benchmark/cases.jsonl")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/ablation_results.json")
    )
    args = parser.parse_args()
    results = run_ablations_file(args.cases, args.output)
    summary = {
        name: {
            "exact_accuracy": values["exact_accuracy"],
            "human_routing_rate": values["human_routing_rate"],
            "auto_harmful_rate": values["auto_harmful_rate"],
        }
        for name, values in results["methods"].items()
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
