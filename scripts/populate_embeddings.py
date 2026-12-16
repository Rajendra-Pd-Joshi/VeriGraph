#!/usr/bin/env python3
"""Dry-run or apply Step 6.30 lexical embedding population to PostgreSQL."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.backend import embedding_population_plan, populate_embeddings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="plan only (default)")
    mode.add_argument("--apply", action="store_true", help="upsert into PostgreSQL")
    args = parser.parse_args()
    result = (
        populate_embeddings(args.sqlite)
        if args.apply
        else embedding_population_plan(args.sqlite)
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
