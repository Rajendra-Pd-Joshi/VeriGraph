#!/usr/bin/env python3
"""Refresh static demo headline data from recorded explorer/evaluation artefacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    demo_path = ROOT / "docs" / "demo-data.json"
    explorer = json.loads((ROOT / "docs" / "explorer-data.json").read_text())
    evaluation = json.loads((ROOT / "reports" / "evaluation_results.json").read_text())
    constraints = json.loads(
        (ROOT / "reports" / "identifier_canonicalisation_results.json").read_text()
    )
    demo = json.loads(demo_path.read_text())
    summary = explorer["summary"]
    demo["stats"] = {
        "works": summary["predicates"].get("publication_date", 0),
        "entities": summary["entities"],
        "assertions": summary["assertions"],
        "violations": constraints["violations"],
        "benchmark_cases": evaluation["methods"]["hybrid"]["cases"],
        "human_review": round(
            evaluation["methods"]["hybrid"]["cases"]
            * evaluation["methods"]["hybrid"]["human_routing_rate"]
        ),
    }
    demo["results"] = evaluation
    demo["evidence_status"] = {
        "source": "docs/explorer-data.json + reports/evaluation_results.json + reports/identifier_canonicalisation_results.json",
        "dashboard_panels": [p["id"] for p in explorer["dashboard"]["panels"]],
        "limitations": [
            "Headline repair metrics are synthetic-benchmark results, not real-world accuracy.",
            "Natural conflicts are 124/390 labelled (AI-assisted); live LLM-only baseline recorded at 48.5% test exact; live PostgreSQL remains not-run.",
        ],
    }
    text = json.dumps(demo, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    demo_path.write_text(text, encoding="utf-8")
    print(json.dumps({
        "stats": demo["stats"],
        "panels": demo["evidence_status"]["dashboard_panels"],
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
