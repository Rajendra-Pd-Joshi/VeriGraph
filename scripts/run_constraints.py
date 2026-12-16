#!/usr/bin/env python3
"""Run VeriGraph constraints (C1--C9) against a graph database.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/run_constraints.py \
        --snapshot-dir data/snapshots/<snapshot> \
        [--out reports/identifier_canonicalisation_results.json]

The engine rewrites the constraints/violations tables in the target
database, so run it against a copy when the recorded Phase A violation
table (C1--C8, 1,362 violations) must stay untouched. See
docs/CONSTRAINTS.md.
"""

import argparse
import json
from pathlib import Path

from verigraph.constraints import run_constraints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    snapshot_dir = Path(args.snapshot_dir)
    profile = run_constraints(snapshot_dir / "graph" / "verigraph.sqlite")
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(profile, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(profile, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
