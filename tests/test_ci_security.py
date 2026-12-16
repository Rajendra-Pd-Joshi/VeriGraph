"""Step 6.22: CI / reproducibility / security hardening."""

import json
import tempfile
import unittest
from pathlib import Path

from verigraph.reproducibility import (
    check_ignore_rules,
    verify_cases_manifest,
    verify_json_tree,
)
from verigraph.security import scan_text, scan_tree

ROOT = Path(__file__).resolve().parents[1]


class SecretScanTests(unittest.TestCase):
    def test_detects_credential_shapes_without_echoing_them(self):
        fake = "sk-or-v1-" + "a" * 32
        findings = scan_text(f"key = {fake}\n", "x.py")
        self.assertEqual([str(f) for f in findings], ["x.py:1:openrouter-key"])
        self.assertNotIn(fake, str(findings))

    def test_placeholders_and_regex_sources_do_not_match(self):
        text = (
            "OPENROUTER_API_KEY=<redacted>\n"
            'pattern = r"sk-or-v1-[A-Za-z0-9_-]+"  # detector source\n'
            "POSTGRES_PASSWORD=<redacted>\n"
        )
        self.assertEqual(scan_text(text), [])

    def test_publishable_tree_is_clean(self):
        result = scan_tree(ROOT)
        self.assertEqual(result["findings"], [])
        self.assertGreater(result["files_scanned"], 50)


class ReproducibilityTests(unittest.TestCase):
    def test_committed_benchmarks_match_manifests(self):
        for name, cases in (("benchmark", 600), ("natural_conflicts", 390)):
            result = verify_cases_manifest(ROOT / "data" / name)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["actual_cases"], cases)

    def test_tampered_cases_fail_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "cases.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
            (directory / "manifest.json").write_text(
                json.dumps(
                    {"benchmark": "x", "cases": 1, "cases_sha256": "0" * 64}
                ),
                encoding="utf-8",
            )
            self.assertFalse(verify_cases_manifest(directory)["ok"])

    def test_json_reports_parse_and_ignore_rules_hold(self):
        self.assertTrue(verify_json_tree(ROOT)["ok"])
        self.assertTrue(check_ignore_rules(ROOT)["ok"])


class CiWorkflowTests(unittest.TestCase):
    def test_workflow_is_read_only_and_secret_free(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("requirements-ci.txt", workflow)
        self.assertIn("scripts/check_project.py", workflow)
        self.assertIn("unittest discover", workflow)
        self.assertNotIn("secrets.", workflow)

    def test_ci_requirements_are_exactly_pinned(self):
        lines = [
            line.strip()
            for line in (ROOT / "requirements-ci.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.assertTrue(lines)
        for line in lines:
            self.assertIn("==", line)
            self.assertNotIn(">=", line)


class ApiHardeningTests(unittest.TestCase):
    def test_security_headers_and_docs_disabled(self):
        from fastapi.testclient import TestClient

        from verigraph.api import app

        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("default-src 'none'", response.headers["content-security-policy"])
        self.assertEqual(client.get("/docs").status_code, 404)
        self.assertEqual(client.get("/openapi.json").status_code, 200)


if __name__ == "__main__":
    unittest.main()
