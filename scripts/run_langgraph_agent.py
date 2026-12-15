#!/usr/bin/env python3
"""Run benchmark cases through the compiled LangGraph repair workflow."""

import argparse
import json
from pathlib import Path

from verigraph.langgraph_agent import run_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="data/benchmark/cases.jsonl")
    args = parser.parse_args()
    print(json.dumps(run_benchmark(Path(args.cases)), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
