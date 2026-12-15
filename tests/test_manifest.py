import unittest
from pathlib import Path

from verigraph.config import load_json
from verigraph.manifest import canonical_json_sha256, validate_manifest

ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def test_example_manifest_is_valid_but_not_a_snapshot(self) -> None:
        manifest = load_json(ROOT / "data" / "manifests" / "example_manifest.json")
        validate_manifest(manifest)
        self.assertEqual(manifest["status"], "failed")
        self.assertIn("EXAMPLE ONLY", manifest["notes"][0])

    def test_cohort_query_has_four_equal_strata(self) -> None:
        cohort = load_json(ROOT / "config" / "cohort_query.json")
        self.assertEqual(cohort["target_works"], 1200)
        self.assertEqual(len(cohort["strata"]), 4)
        self.assertEqual(sum(item["target_works"] for item in cohort["strata"]), 1200)
        self.assertNotIn("abstract", cohort["crossref"]["select"])

    def test_canonical_hash_ignores_key_order(self) -> None:
        self.assertEqual(
            canonical_json_sha256({"b": 2, "a": 1}),
            canonical_json_sha256({"a": 1, "b": 2}),
        )


if __name__ == "__main__":
    unittest.main()
