#!/usr/bin/env python3
"""CI gate: secret scan + artefact reproducibility checks (Step 6.22).

Usage: PYTHONPATH=src python scripts/check_project.py [--root .]
Prints a JSON summary; exit 1 if any check fails. Findings never include
matched secret text.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.reproducibility import (  # noqa: E402
    check_ignore_rules,
    verify_cases_manifest,
    verify_json_tree,
)
from verigraph.security import scan_tree  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = Path(args.root)

    secrets = scan_tree(root)
    benchmarks = [
        verify_cases_manifest(root / "data" / "benchmark"),
        verify_cases_manifest(root / "data" / "natural_conflicts"),
    ]
    json_tree = verify_json_tree(root)
    ignores = check_ignore_rules(root)
    ok = (
        not secrets["findings"]
        and all(item["ok"] for item in benchmarks)
        and json_tree["ok"]
        and ignores["ok"]
    )
    print(
        json.dumps(
            {
                "ok": ok,
                "secret_scan": secrets,
                "benchmarks": benchmarks,
                "json_reports_checked": len(json_tree["checked"]),
                "json_errors": json_tree["errors"],
                "ignore_rules": ignores,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
