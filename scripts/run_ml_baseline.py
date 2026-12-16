#!/usr/bin/env python3
"""Run the Step 6.17 embedding/ML baseline + ablations.

Fits on the train split only; writes reports/ml_baseline_results.json and
prints a validation/test summary table. Pure stdlib, no network, no LLM.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.ml_baseline import run_file  # noqa: E402


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    results = run_file(
        root / "data" / "benchmark" / "cases.jsonl",
        root / "reports" / "ml_baseline_results.json",
    )
    print(f"split sizes: {results['protocol']['split_sizes']}")
    print(f"tfidf vocabulary (train-fitted): {results['protocol']['tfidf_vocabulary']}")
    print(f"{'config':42s} {'val act':>8s} {'val exact':>9s} {'test act':>8s} {'test exact':>10s} {'test F1':>8s} {'route':>6s}")
    for name, splits in results["configs"].items():
        v, t = splits["validation"], splits["test"]
        print(
            f"{name:42s} {v['action_accuracy']:8.3f} {v['exact_repair_accuracy']:9.3f} "
            f"{t['action_accuracy']:8.3f} {t['exact_repair_accuracy']:10.3f} "
            f"{t['macro_f1_action']:8.3f} {t['human_routing_rate_at_0.60']:6.3f}"
        )
    print("wrote reports/ml_baseline_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
