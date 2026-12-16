#!/usr/bin/env python3
"""Fetch Wikidata entities linked from ROR and expand the graph."""

import argparse
import json
from pathlib import Path

from verigraph.wikidata import expand_graph, fetch_wikidata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True)
    args = parser.parse_args()
    snapshot = Path(args.snapshot_dir)
    result = {"fetch": fetch_wikidata(snapshot), "graph": expand_graph(snapshot)}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
