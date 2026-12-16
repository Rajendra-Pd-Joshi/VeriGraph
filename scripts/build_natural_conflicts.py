#!/usr/bin/env python3
"""Build the unlabelled natural-conflict benchmark from a graph snapshot."""

import argparse
import json
from pathlib import Path

from verigraph.natural_conflicts import build_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="graph verigraph.sqlite")
    parser.add_argument(
        "--output", default="data/natural_conflicts/cases.jsonl"
    )
    parser.add_argument(
        "--manifest", default="data/natural_conflicts/manifest.json"
    )
    parser.add_argument("--cap-per-category", type=int, default=60)
    parser.add_argument(
        "--ror-organizations",
        help="optional ROR organizations.jsonl to fill candidate names",
    )
    args = parser.parse_args()
    manifest = build_benchmark(
        Path(args.database),
        Path(args.output),
        Path(args.manifest),
        cap_per_category=args.cap_per_category,
        ror_organizations_path=(
            Path(args.ror_organizations) if args.ror_organizations else None
        ),
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
