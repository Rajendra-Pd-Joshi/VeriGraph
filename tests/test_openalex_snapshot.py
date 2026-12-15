import json
import tempfile
import unittest
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path

from verigraph.config import load_json
from verigraph.connectors.openalex import OpenAlexClient, build_filter
from verigraph.snapshot import build_openalex_snapshot

ROOT = Path(__file__).resolve().parents[1]


class OpenAlexSnapshotTests(unittest.TestCase):
    def test_filter_matches_locked_cohort(self) -> None:
        config = load_json(ROOT / "config" / "cohort_query.json")
        self.assertEqual(
            build_filter(config),
            "publication_year:2018-2025,"
            "type:article|conference-paper|preprint,"
            "language:en,is_retracted:false",
        )

    def test_snapshot_writes_jsonl_and_redacted_manifest(self) -> None:
        config = load_json(ROOT / "config" / "cohort_query.json")
        seen_headers = []

        def fake_transport(url: str, headers: dict[str, str]) -> dict:
            seen_headers.append(headers)
            params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            search = params["search"][0]
            return {
                "meta": {"count": 1, "next_cursor": None},
                "results": [{"id": f"https://openalex.org/{abs(hash(search)) % 1000}"}],
            }

        client = OpenAlexClient(config, api_key="secret-test-key", transport=fake_transport)
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path, manifest = build_openalex_snapshot(
                config_path=ROOT / "config" / "cohort_query.json",
                output_root=Path(tmp),
                api_key="secret-test-key",
                candidate_cap_override=1,
                client=client,
                now=datetime(2026, 12, 15, tzinfo=UTC),
            )
            self.assertTrue(manifest_path.exists())
            self.assertEqual(manifest["sources"][0]["record_count"], 4)
            self.assertEqual(len(manifest["sources"][0]["files"]), 4)
            self.assertNotIn("secret-test-key", manifest_path.read_text())
            self.assertTrue(
                all(
                    header.get("Authorization") == "Bearer secret-test-key"
                    for header in seen_headers
                )
            )
            for file_info in manifest["sources"][0]["files"]:
                lines = (manifest_path.parent / file_info["path"]).read_text().splitlines()
                self.assertEqual(len(lines), 1)
                self.assertIn("id", json.loads(lines[0]))


if __name__ == "__main__":
    unittest.main()
