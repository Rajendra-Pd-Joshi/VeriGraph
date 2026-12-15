import unittest

from verigraph.selection import allocate_quotas, select_stratum


def record(index: int, *, doi: bool, year: int = 2024, work_type: str = "article"):
    return {
        "id": f"https://openalex.org/W{index}",
        "doi": f"https://doi.org/10.1000/{index}" if doi else None,
        "title": f"Work {index}",
        "publication_year": year,
        "type": work_type,
        "is_retracted": False,
        "authorships": [{"institutions": [{"ror": "https://ror.org/123"}]}],
    }


class SelectionTests(unittest.TestCase):
    def test_allocate_quotas_respects_caps_and_total(self) -> None:
        quotas = allocate_quotas({"a": 100, "b": 4, "c": 1}, 20)
        self.assertEqual(sum(quotas.values()), 20)
        self.assertLessEqual(quotas["b"], 4)
        self.assertLessEqual(quotas["c"], 1)

    def test_select_stratum_honours_doi_mix_and_exclusions(self) -> None:
        config = {
            "seed": "test",
            "publication_years": {"from": 2018, "to": 2025},
            "work_types": ["article", "conference-paper", "preprint"],
        }
        records = [record(i, doi=True, year=2018 + i % 8) for i in range(100)]
        records += [record(1000 + i, doi=False, year=2018 + i % 8) for i in range(50)]
        selected = select_stratum(
            records,
            config=config,
            target=50,
            excluded_ids={"https://openalex.org/W1"},
        )
        self.assertEqual(len(selected), 50)
        self.assertEqual(sum(bool(item["doi"]) for item in selected), 40)
        self.assertNotIn(
            "https://openalex.org/W1", {item["id"] for item in selected}
        )


if __name__ == "__main__":
    unittest.main()
