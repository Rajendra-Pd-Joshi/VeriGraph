#!/usr/bin/env python3
"""Run the VeriGraph repair agent over benchmark cases."""

import argparse
import json
from pathlib import Path

from verigraph.agent import run_agent_queue


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="data/benchmark/cases.jsonl")
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    result = run_agent_queue(
        Path(args.cases),
        Path(args.snapshot_dir) / "graph" / "verigraph.sqlite",
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
