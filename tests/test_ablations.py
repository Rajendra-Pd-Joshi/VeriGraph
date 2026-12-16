import unittest

from verigraph.ablations import METHODS, run_ablations, stress_cases


def case(case_id: str, case_type: str, expected: dict, evidence=None) -> dict:
    return {
        "case_id": case_id,
        "case_type": case_type,
        "split": "test",
        "work": {
            "entity_id": f"work:{case_id}",
            "authors": [{"entity_id": "author:right", "name": "Right Author"}],
            "venues": [{"entity_id": "venue:right"}],
            "doi": "10.1000/right",
            "publication_year": "2024",
        },
        "corrupted_assertion": {
            "predicate": "affiliated_with" if case_type == "wrong_affiliation" else "authored_by",
            "object_id": "wrong",
            "object_name": "Right Author",
            "evidence": [],
        },
        "expected_repair": expected,
        "evidence": evidence if evidence is not None else [{"type": "source"}],
    }


class AblationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cases = [
            case(
                "affiliation",
                "wrong_affiliation",
                {"action": "replace", "target_id": "institution:right"},
                [{"institution": {"entity_id": "institution:right"}}],
            ),
            case(
                "duplicate",
                "duplicate_researcher",
                {"action": "merge", "target_id": "author:right"},
                [{"researcher": {"entity_id": "author:right"}}],
            ),
        ]

    def test_provenance_ablation_blocks_actionable_repairs(self) -> None:
        proposal = METHODS["no_provenance"](self.cases[0])
        self.assertEqual(proposal["action"], "no_change")
        self.assertEqual(proposal["route"], "human")

    def test_no_human_routing_auto_applies_high_risk_repair(self) -> None:
        proposal = METHODS["no_human_routing"](self.cases[0])
        self.assertEqual(proposal["action"], "replace")
        self.assertEqual(proposal["route"], "auto")

    def test_results_include_statistics_and_failure_taxonomy(self) -> None:
        results = run_ablations(self.cases)
        full = results["methods"]["full_hybrid"]
        self.assertEqual(full["exact_accuracy"], 1.0)
        self.assertEqual(full["failure_taxonomy"], {"exact": 2})
        self.assertEqual(full["bootstrap"]["clusters"], 2)
        self.assertIn("expected_calibration_error", full["calibration"])
        self.assertEqual(
            results["paired_tests"]["full_hybrid_vs_rule_only"][
                "left_correct_right_wrong"
            ],
            1,
        )
        self.assertEqual(results["routing"]["review_budget"], 1)

    def test_stress_scenarios_preserve_labels_and_expose_evidence_risk(self) -> None:
        ambiguous = stress_cases(self.cases, "ambiguous_context")
        self.assertEqual(ambiguous[0]["expected_repair"], self.cases[0]["expected_repair"])
        self.assertEqual(METHODS["full_hybrid"](ambiguous[1])["target_id"], "author:right")
        dropout = stress_cases(self.cases, "evidence_dropout")
        self.assertEqual(METHODS["full_hybrid"](dropout[1])["action"], "no_change")
        self.assertEqual(METHODS["no_validator"](dropout[1])["action"], "merge")
        misleading = stress_cases(self.cases, "misleading_evidence")
        self.assertNotEqual(
            METHODS["full_hybrid"](misleading[0])["target_id"], "institution:right"
        )
        with self.assertRaises(ValueError):
            stress_cases(self.cases, "unknown")

    def test_empty_cases_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run_ablations([])


if __name__ == "__main__":
    unittest.main()
