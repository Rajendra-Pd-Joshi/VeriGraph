#!/usr/bin/env python3
"""Evaluate VeriGraph repair baselines."""

import argparse
import json
from pathlib import Path

from verigraph.evaluation import evaluate_file


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="data/benchmark/cases.jsonl")
    parser.add_argument("--output", default="reports/evaluation_results.json")
    args = parser.parse_args()
    print(json.dumps(evaluate_file(Path(args.cases), Path(args.output)), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
