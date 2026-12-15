import unittest
import urllib.parse
from pathlib import Path

from verigraph.config import load_json
from verigraph.connectors.crossref import CrossrefClient, normalize_doi

ROOT = Path(__file__).resolve().parents[1]


class CrossrefTests(unittest.TestCase):
    def test_normalize_doi(self) -> None:
        self.assertEqual(
            normalize_doi("https://doi.org/10.1000/ABC"), "10.1000/abc"
        )

    def test_batch_strips_abstract_and_reports_missing(self) -> None:
        config = load_json(ROOT / "config" / "cohort_query.json")
        seen = []

        def fake_transport(url: str, headers: dict[str, str]) -> dict:
            seen.append(url)
            return {
                "message": {
                    "items": [
                        {
                            "DOI": "10.1000/a",
                            "title": ["A"],
                            "abstract": "must be removed",
                        }
                    ]
                }
            }

        client = CrossrefClient(
            config,
            transport=fake_transport,
            delay_seconds=0,
            sleep=lambda _: None,
        )
        records, missing = client.fetch_dois(
            ["https://doi.org/10.1000/A", "10.1000/missing"]
        )
        self.assertEqual(len(records), 1)
        self.assertNotIn("abstract", records[0])
        self.assertEqual(missing, ["10.1000/missing"])
        params = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0]).query)
        self.assertIn("doi:10.1000/a", params["filter"][0])
        self.assertNotIn("abstract", params["select"][0].split(","))


if __name__ == "__main__":
    unittest.main()
