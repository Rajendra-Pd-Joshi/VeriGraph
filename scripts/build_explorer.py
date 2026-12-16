"""Build the static explorer/dashboard payload for the GitHub Pages demo.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/build_explorer.py \
        --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
        --out docs/explorer-data.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from verigraph.explorer import build_explorer_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--reports", default=Path("reports"), type=Path)
    parser.add_argument("--data", default=Path("data"), type=Path)
    parser.add_argument("--out", default=Path("docs/explorer-data.json"), type=Path)
    parser.add_argument("--contested-limit", type=int, default=12)
    args = parser.parse_args()
    payload = build_explorer_payload(
        args.db, args.reports, args.data, contested_limit=args.contested_limit
    )
    text = json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(args.out),
        "bytes": len(text.encode()),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "entities": payload["summary"]["entities"],
        "assertions": payload["summary"]["assertions"],
        "contested_examples": len(payload["contested_examples"]),
        "panels": {p["id"]: p["status"] for p in payload["dashboard"]["panels"]},
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
