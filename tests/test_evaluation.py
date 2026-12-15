import unittest

from verigraph.evaluation import evaluate


class EvaluationTests(unittest.TestCase):
    def test_hybrid_uses_affiliation_evidence(self) -> None:
        case = {
            "case_type": "wrong_affiliation",
            "split": "test",
            "work": {"authors": [], "venues": []},
            "corrupted_assertion": {"predicate": "affiliated_with", "object_id": "wrong"},
            "expected_repair": {"action": "replace", "target_id": "right"},
            "evidence": [{"institution": {"entity_id": "right"}}],
        }
        results = evaluate([case])
        self.assertEqual(results["rule_only"]["exact_repair_accuracy"], 0)
        self.assertEqual(results["hybrid"]["exact_repair_accuracy"], 1)
        self.assertEqual(results["hybrid"]["human_routing_rate"], 1)


if __name__ == "__main__":
    unittest.main()
