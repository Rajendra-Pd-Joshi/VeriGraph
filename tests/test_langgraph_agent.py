import unittest

from verigraph.langgraph_agent import build_repair_graph, resume_case, run_case


class LangGraphAgentTests(unittest.TestCase):
    def test_human_review_interrupt_and_resume(self) -> None:
        graph = build_repair_graph()
        case = {
            "case_id": "case:langgraph:1",
            "case_type": "wrong_affiliation",
            "work": {"authors": [], "venues": []},
            "corrupted_assertion": {"predicate": "affiliated_with"},
            "evidence": [{"institution": {"entity_id": "right"}}],
        }
        interrupted = run_case(graph, case)
        self.assertEqual(interrupted["status"], "human_review")
        resumed = resume_case(graph, case["case_id"], "approved")
        self.assertEqual(resumed["status"], "human_review_complete")
        self.assertEqual(resumed["review_decision"], "approved")


if __name__ == "__main__":
    unittest.main()
