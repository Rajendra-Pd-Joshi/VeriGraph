#!/usr/bin/env python3
"""Generate docs/TECHNICAL_REPORT.md and reports/claim_ledger.json.

Both outputs are derived from recorded artefacts only.  ``--check``
regenerates in memory and exits non-zero if the committed files drift
from the evidence, so a changed result cannot leave stale prose behind.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.technical_report import (  # noqa: E402
    build_claim_ledger,
    ledger_as_dict,
    load_evidence,
    render_report,
)

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "docs" / "TECHNICAL_REPORT.md"
LEDGER_PATH = ROOT / "reports" / "claim_ledger.json"


def generate(root: Path = ROOT) -> tuple[str, str]:
    evidence = load_evidence(root)
    claims = build_claim_ledger(evidence)
    report = render_report(evidence, claims)
    ledger = json.dumps(ledger_as_dict(claims), indent=2, sort_keys=True) + "\n"
    return report, ledger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if committed report/ledger differ from regeneration",
    )
    args = parser.parse_args()

    report, ledger = generate()
    if args.check:
        drift = []
        for path, expected in ((REPORT_PATH, report), (LEDGER_PATH, ledger)):
            actual = path.read_text(encoding="utf-8") if path.is_file() else None
            if actual != expected:
                drift.append(str(path.relative_to(ROOT)))
        if drift:
            print(f"drift detected, regenerate: {', '.join(drift)}")
            return 1
        print("technical report and claim ledger match recorded evidence")
        return 0

    REPORT_PATH.write_text(report, encoding="utf-8")
    LEDGER_PATH.write_text(ledger, encoding="utf-8")
    print(f"wrote {REPORT_PATH.relative_to(ROOT)} ({len(report)} bytes)")
    print(f"wrote {LEDGER_PATH.relative_to(ROOT)} ({len(ledger)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
