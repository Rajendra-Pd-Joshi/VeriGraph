import unittest

from verigraph.wikidata import _compact_entity


class WikidataTests(unittest.TestCase):
    def test_compact_entity_keeps_selected_claims(self) -> None:
        entity = {
            "id": "Q1",
            "labels": {"en": {"value": "Example"}},
            "descriptions": {"en": {"value": "University"}},
            "claims": {
                "P17": [
                    {
                        "mainsnak": {
                            "datavalue": {"value": {"id": "Q668"}}
                        }
                    }
                ],
                "P999": [
                    {"mainsnak": {"datavalue": {"value": "ignored"}}}
                ],
            },
        }
        compact = _compact_entity(entity)
        self.assertEqual(compact["claims"], {"P17": ["Q668"]})


if __name__ == "__main__":
    unittest.main()
