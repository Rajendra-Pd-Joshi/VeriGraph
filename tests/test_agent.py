import unittest

from verigraph.agent import RepairAgent, RepairProposal, RepairTools


class AgentTests(unittest.TestCase):
    def test_validator_rejects_evidence_free_repair(self) -> None:
        proposal = RepairProposal(
            case_id="case:1",
            action="replace",
            route="auto",
            confidence=0.9,
            target_id="institution:1",
            evidence=[],
        )
        result = RepairTools().validate_proposal(proposal)
        self.assertFalse(result["valid"])
        self.assertIn("missing_evidence", result["errors"])

    def test_agent_routes_wrong_affiliation_to_human(self) -> None:
        case = {
            "case_id": "case:1",
            "case_type": "wrong_affiliation",
            "work": {"authors": [], "venues": []},
            "corrupted_assertion": {"predicate": "affiliated_with"},
            "evidence": [{"institution": {"entity_id": "right"}}],
        }
        state = RepairAgent().run(case)
        self.assertEqual(state.status, "human_review")
        self.assertEqual(state.proposal.target_id, "right")


if __name__ == "__main__":
    unittest.main()
