#!/usr/bin/env python3
"""Build the VeriGraph controlled-corruption benchmark."""

import argparse
import json
from pathlib import Path

from verigraph.corruption import build_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    parser.add_argument("--output-dir", default="data/benchmark")
    args = parser.parse_args()
    manifest = build_benchmark(
        Path(args.snapshot_dir) / "graph" / "verigraph.sqlite",
        Path(args.output_dir),
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
