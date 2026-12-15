#!/usr/bin/env python3
"""Build VeriGraph graph version 0 from a complete snapshot."""

import argparse
import json
from pathlib import Path

from verigraph.graph import build_graph


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    snapshot_dir = Path(args.snapshot_dir)
    profile = build_graph(snapshot_dir, snapshot_dir / "graph" / "verigraph.sqlite")
    print(json.dumps(profile, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
