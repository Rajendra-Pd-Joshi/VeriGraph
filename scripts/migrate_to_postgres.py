#!/usr/bin/env python3
"""Migrate a VeriGraph SQLite graph to PostgreSQL/pgvector (Step 6.21).

Default is a dry run: exact per-table counts and content checksums from
the read-only SQLite source, nothing written anywhere. ``--apply``
requires VERIGRAPH_DATABASE_URL in the environment and the psycopg
deploy extra, copies idempotently, and verifies PostgreSQL counts
against the plan before reporting success.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.postgres import apply_migration, migration_plan  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="plan only (default)")
    mode.add_argument("--apply", action="store_true", help="copy into PostgreSQL")
    args = parser.parse_args()

    if args.apply:
        result = apply_migration(args.sqlite)
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        plan = migration_plan(args.sqlite)
        print(json.dumps({"mode": "dry-run", **plan}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
