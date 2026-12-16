import unittest

from verigraph.gateway import OpenRouterGateway
from verigraph.guardrails import GuardrailError, guard_case


class GatewayTests(unittest.TestCase):
    def test_gateway_fallback_payload_and_guardrails(self) -> None:
        seen = {}

        def transport(payload, api_key):
            seen.update(payload)
            return {
                "model": "openai/gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": '{"action":"replace","route":"auto","confidence":0.9,"target_id":"right","rationale":"evidence"}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
            }

        gateway = OpenRouterGateway(api_key="test-only", transport=transport)
        case = {
            "case_id": "case:1",
            "case_type": "wrong_affiliation",
            "work": {"title": "Example"},
            "corrupted_assertion": {"predicate": "affiliated_with"},
            "evidence": [{"institution": {"entity_id": "right"}}],
            "expected_repair": {"action": "replace", "target_id": "right"},
        }
        proposal = gateway.propose(case)
        self.assertEqual(proposal["route"], "human")
        self.assertNotIn("expected_repair", seen["messages"][1]["content"])
        self.assertGreaterEqual(len(seen["models"]), 2)

    def test_guardrail_rejects_secret(self) -> None:
        with self.assertRaises(GuardrailError):
            guard_case({"case_id": "x", "work": {"title": "sk-or-v1-example"}})


if __name__ == "__main__":
    unittest.main()
