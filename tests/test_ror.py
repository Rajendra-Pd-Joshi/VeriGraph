import unittest

from verigraph.connectors.ror import RORClient, filter_organizations


class RORTests(unittest.TestCase):
    def test_filter_organizations_reports_missing(self) -> None:
        records = [{"id": "https://ror.org/037wpkx04", "names": []}]
        found, missing = filter_organizations(
            records, {"https://ror.org/037wpkx04", "https://ror.org/000000000"}
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(missing, ["000000000"])

    def test_affiliation_match_keeps_chosen_as_candidate(self) -> None:
        def fake_transport(url: str, headers: dict[str, str]) -> dict:
            self.assertIn("affiliation=", url)
            return {
                "items": [
                    {
                        "organization": {"id": "https://ror.org/037wpkx04"},
                        "score": 0.99,
                        "chosen": True,
                        "matching_type": "EXACT",
                        "substring": "University of Minho",
                    }
                ]
            }

        client = RORClient(
            transport=fake_transport, delay_seconds=0, sleep=lambda _: None
        )
        result = client.match_affiliation("University of Minho, Portugal")
        self.assertTrue(result["candidates"][0]["chosen"])
        self.assertEqual(result["candidates"][0]["ror_id"], "https://ror.org/037wpkx04")


if __name__ == "__main__":
    unittest.main()
