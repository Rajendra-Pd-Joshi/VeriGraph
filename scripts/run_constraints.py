#!/usr/bin/env python3
"""Run VeriGraph constraints against graph version 0."""

import argparse
import json
from pathlib import Path

from verigraph.constraints import run_constraints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    snapshot_dir = Path(args.snapshot_dir)
    profile = run_constraints(snapshot_dir / "graph" / "verigraph.sqlite")
    print(json.dumps(profile, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
