import unittest
from pathlib import Path

from verigraph.config import load_json, validate_sources

ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_locked_phase_a_sources(self) -> None:
        config = load_json(ROOT / "config" / "sources.json")
        validate_sources(config)
        self.assertEqual(
            [item["name"] for item in config["phase_a"]],
            ["openalex", "crossref", "ror"],
        )

    def test_cohort_is_configuration_only(self) -> None:
        cohort = load_json(ROOT / "config" / "cohort.json")
        self.assertEqual(cohort["domain"], "scholarly_ecosystem")
        self.assertEqual(
            cohort["status"], "configuration_only_no_snapshot_fetched_yet"
        )


if __name__ == "__main__":
    unittest.main()
