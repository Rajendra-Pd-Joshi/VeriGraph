"""DeepEval suite for repair proposals.

The deterministic exact-repair metric is the headline score. LLM-judged
faithfulness can be added later, but it must not replace labelled repair
correctness.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


class ExactRepairMetric(BaseMetric):
    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.score = 0.0
        self.success = False
        self.reason = ""

    def measure(self, test_case: LLMTestCase) -> float:
        expected = json.loads(test_case.expected_output or "{}")
        actual = json.loads(test_case.actual_output or "{}")
        exact = actual.get("action") == expected.get("action") and all(
            actual.get(key) == expected[key]
            for key in ("target_id", "target_ids", "target_value")
            if key in expected
        )
        self.score = 1.0 if exact else 0.0
        self.success = self.score >= self.threshold
        self.reason = "Exact repair match" if exact else "Repair differs from label"
        return self.score

    async def a_measure(self, test_case: LLMTestCase) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return self.success

    @property
    def __name__(self) -> str:
        return "Exact Repair"


def build_test_cases(cases_path: Path, results_path: Path) -> list[LLMTestCase]:
    cases = {
        case["case_id"]: case
        for case in (json.loads(line) for line in cases_path.open(encoding="utf-8"))
    }
    results = json.loads(results_path.read_text(encoding="utf-8"))
    test_cases = []
    for row in results.get("rows", []):
        case = cases[row["case_id"]]
        test_cases.append(
            LLMTestCase(
                input=json.dumps(
                    {
                        "case_type": case["case_type"],
                        "corrupted_assertion": case["corrupted_assertion"],
                        "evidence": case["evidence"],
                    }
                ),
                actual_output=json.dumps(row["proposal"]),
                expected_output=json.dumps(case["expected_repair"]),
                retrieval_context=[json.dumps(case["evidence"])],
            )
        )
    return test_cases


def run_suite(cases_path: Path, results_path: Path) -> dict[str, Any]:
    metric = ExactRepairMetric()
    scores = [metric.measure(case) for case in build_test_cases(cases_path, results_path)]
    return {
        "metric": "Exact Repair",
        "cases": len(scores),
        "mean_score": sum(scores) / max(1, len(scores)),
        "passed": sum(score == 1.0 for score in scores),
    }
