"""Audit duplicate entities and emit non-destructive merge proposals.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/audit_entity_resolution.py \
        --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
        --out reports/entity_resolution_results.json

The graph is opened read-only; nothing is merged. See
docs/ENTITY_RESOLUTION.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from verigraph.entity_resolution import write_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument(
        "--out", default=Path("reports/entity_resolution_results.json"), type=Path
    )
    args = parser.parse_args()
    report = write_report(args.db, args.out)
    summary = {
        key: report[key]
        for key in (
            "entities",
            "assertions",
            "identifier_quality",
            "strong_identifier_components",
            "components_by_tier",
            "entities_in_merge_proposals",
            "assertions_touching_merge_proposals",
            "contested_funder_doi_groups",
            "weak_name_only_groups_by_type",
            "report_sha256",
        )
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
