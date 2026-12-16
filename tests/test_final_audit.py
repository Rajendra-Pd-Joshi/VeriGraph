import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "final_audit", ROOT / "scripts" / "final_audit.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FinalAuditTests(unittest.TestCase):
    def test_verdict_and_gates_are_explicit(self):
        audit = MODULE.build_audit()
        self.assertEqual(audit["verdict"], "complete except named external gates")
        gates = {gate["gate"] for gate in audit["external_gates"]}
        self.assertNotIn("Live LLM baseline", gates)
        self.assertIn("Natural-conflict adjudication", gates)
        self.assertGreater(audit["llm_spend_usd"], 0)

    def test_completion_doc_splits_safe_and_unsafe_wording(self):
        text = MODULE.render_completion(MODULE.build_audit())
        self.assertIn("Complete except named external gates", text)
        self.assertIn("Safe CV / motivation wording", text)
        self.assertIn("Unsafe wording", text)
        self.assertIn("124/390 labelled", text)


if __name__ == "__main__":
    unittest.main()
