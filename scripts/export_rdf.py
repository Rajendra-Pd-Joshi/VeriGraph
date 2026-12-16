"""Export the VeriGraph assertion store to RDF/Turtle and SHACL-validate it.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/export_rdf.py \
        --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
        --out-dir data/rdf [--max-assertions 20000]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.rdf_export import write_export


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--out-dir", default=Path("data/rdf"), type=Path)
    parser.add_argument(
        "--max-assertions",
        type=int,
        default=None,
        help="Bound the export deterministically (assertion_id order).",
    )
    args = parser.parse_args()
    report = write_export(args.db, args.out_dir, max_assertions=args.max_assertions)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
