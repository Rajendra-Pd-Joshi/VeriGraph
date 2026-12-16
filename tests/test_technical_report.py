"""Step 6.23: evidence-generated technical report + claim ledger."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from verigraph.technical_report import (  # noqa: E402
    build_claim_ledger,
    check_forbidden,
    ledger_as_dict,
    load_evidence,
    render_report,
)
import build_technical_report  # noqa: E402


class ClaimLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = load_evidence(ROOT)
        cls.claims = build_claim_ledger(cls.evidence)
        cls.by_id = {claim.claim_id: claim for claim in cls.claims}

    def test_every_claim_has_evidence_status_and_limitation(self):
        for claim in self.claims:
            self.assertTrue((ROOT / claim.evidence).is_file(), claim.claim_id)
            self.assertIn(
                claim.status,
                ("verified", "synthetic-ceiling", "synthetic-stress", "silver-labelled", "unlabelled", "mock-tested", "not-run", "externally-gated", "live-synthetic", "partially-adjudicated"),
            )
            self.assertTrue(claim.limitation.strip(), claim.claim_id)

    def test_values_come_from_recorded_artefacts(self):
        evaluation = self.evidence["evaluation"]["methods"]
        self.assertIn(
            f"{evaluation['hybrid']['exact_repair_accuracy'] * 100:.1f}%",
            self.by_id["hybrid-repair"].value,
        )
        explorer = self.evidence["explorer"]["summary"]
        self.assertIn(f"{explorer['entities']:,}", self.by_id["graph-size"].value)
        rdf = self.evidence["rdf_validation"]
        self.assertIn(f"{rdf['total_triples']:,}", self.by_id["rdf-shacl"].value)

    def test_unproven_claims_are_not_run_or_unlabelled(self):
        self.assertEqual(self.by_id["llm-only-baseline"].status, "live-synthetic", "partially-adjudicated")
        self.assertEqual(self.by_id["live-deployment"].status, "not-run")
        self.assertEqual(self.by_id["ci-on-github"].status, "externally-gated")
        self.assertEqual(self.by_id["natural-conflicts"].status, "partially-adjudicated")
        self.assertEqual(self.by_id["hybrid-repair"].status, "synthetic-ceiling")

    def test_ledger_serialises_with_rule(self):
        payload = ledger_as_dict(self.claims)
        self.assertEqual(len(payload["claims"]), len(self.claims))
        self.assertIn("silver-labelled", payload["rule"])
        self.assertIn("mock-tested", payload["rule"])


class TechnicalReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = load_evidence(ROOT)
        cls.claims = build_claim_ledger(cls.evidence)
        cls.report = render_report(cls.evidence, cls.claims)

    def test_report_is_deterministic(self):
        self.assertEqual(self.report, render_report(self.evidence, self.claims))

    def test_report_carries_limitations_with_numbers(self):
        self.assertIn("synthetic-benchmark ceiling, not", self.report)
        self.assertIn("unlabelled", self.report)
        self.assertIn("not-run", self.report)
        self.assertIn("Safe wording", self.report)
        for claim in self.claims:
            self.assertIn(claim.claim_id, self.report)

    def test_no_forbidden_overclaims(self):
        self.assertEqual(check_forbidden(self.report), [])
        self.assertEqual(
            check_forbidden("This is production-ready and state of the art."),
            ["production-ready", "state of the art"],
        )

    def test_committed_outputs_match_regeneration(self):
        report, ledger = build_technical_report.generate(ROOT)
        self.assertEqual(
            (ROOT / "docs" / "TECHNICAL_REPORT.md").read_text(encoding="utf-8"),
            report,
        )
        self.assertEqual(
            (ROOT / "reports" / "claim_ledger.json").read_text(encoding="utf-8"),
            ledger,
        )
        parsed = json.loads(ledger)
        self.assertEqual(len(parsed["claims"]), len(self.claims))


class ReadmeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_readme_links_resolve(self):
        links = re.findall(r"\]\(([^)]+)\)", self.readme)
        local = [link for link in links if not link.startswith(("http", "#"))]
        self.assertTrue(local)
        for link in local:
            target = link.split("#")[0]
            self.assertTrue((ROOT / target).exists(), link)

    def test_readme_has_architecture_results_and_limits(self):
        for heading in ("## Architecture", "## Results", "## Limitations"):
            self.assertIn(heading, self.readme)
        self.assertIn("synthetic", self.readme.lower())
        self.assertEqual(check_forbidden(self.readme), [])


if __name__ == "__main__":
    unittest.main()
