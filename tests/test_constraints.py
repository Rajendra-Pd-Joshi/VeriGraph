import tempfile
import unittest
from pathlib import Path

from verigraph.constraints import run_constraints
from verigraph.graph import GraphStore


class ConstraintTests(unittest.TestCase):
    def test_detects_conflict_and_unresolved_affiliation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph.sqlite"
            store = GraphStore(path)
            work = store.add_entity("work:1", "Work", "Title")
            affiliation = store.add_entity(
                "affiliation:1", "AffiliationString", "Unknown Institute"
            )
            for predicate, value in (
                ("title", "Title"),
                ("publication_year", 2024),
                ("language", "en"),
            ):
                store.add_assertion(
                    subject_id=work,
                    predicate=predicate,
                    literal_value=value,
                    source_record_id="source:a:1",
                    activity_id="activity:ingest-a",
                )
            store.add_assertion(
                subject_id=work,
                predicate="publication_year",
                literal_value=2025,
                source_record_id="source:b:1",
                activity_id="activity:ingest-b",
            )
            store.add_assertion(
                subject_id=affiliation,
                predicate="affiliation_string",
                literal_value="Unknown Institute",
                status="unknown",
                source_record_id="source:a:1",
                activity_id="activity:ingest-a",
            )
            store.finish(
                snapshot_id="test",
                activities=[
                    ("activity:ingest-a", "ingestion", "a", "2026-01-01T00:00:00Z", {}),
                    ("activity:ingest-b", "ingestion", "b", "2026-01-01T00:00:00Z", {}),
                ],
                source_records=[
                    ("source:a:1", "a", "1", None, "activity:ingest-a", "x"),
                    ("source:b:1", "b", "1", None, "activity:ingest-b", "y"),
                ],
            )
            profile = run_constraints(path)
            self.assertEqual(profile["by_constraint"]["C2"], 1)
            self.assertEqual(profile["by_constraint"]["C7"], 1)
            self.assertEqual(profile["by_constraint"]["C3"], 1)
            self.assertNotIn("C9", profile["by_constraint"])

    def _store_with_identifiers(self, directory: str) -> Path:
        path = Path(directory) / "graph.sqlite"
        store = GraphStore(path)
        # Same work twice: ASCII-hyphen DOI vs Unicode-hyphen (U+2010) DOI.
        store.add_entity(
            "work:ascii", "Work", "Paper", {"doi": "10.1000/abc-def"}
        )
        store.add_entity(
            "work:unicode", "Work", "Paper", {"doi": "10.1000/abc‐def"}
        )
        # Malformed DOI (duplicated, space-separated) and bad ORCID checksum.
        store.add_entity(
            "work:malformed", "Work", "Other",
            {"doi": "10.1000/xyz 10.1000/xyz"},
        )
        store.add_entity(
            "researcher:bad", "Researcher", "Bad Checksum",
            {"orcid": "https://orcid.org/0000-0002-1825-0098"},
        )
        # Clean canonical identifiers, incl. resolver-URL convention.
        store.add_entity(
            "researcher:clean", "Researcher", "Clean",
            {"orcid": "https://orcid.org/0000-0002-1825-0097"},
        )
        store.add_entity(
            "venue:clean", "Venue", "Journal", {"issn": "2049-3630"}
        )
        # Identical raw DOI on two entities: merge-proposal territory,
        # not a C9 canonicalisation violation.
        store.add_entity("work:shared-a", "Work", "Shared", {"doi": "10.1000/shared"})
        store.add_entity("work:shared-b", "Work", "Shared", {"doi": "10.1000/shared"})
        store.finish(
            snapshot_id="test",
            activities=[
                ("activity:ingest", "ingestion", "a", "2026-01-01T00:00:00Z", {}),
            ],
            source_records=[
                ("source:a:1", "a", "1", None, "activity:ingest", "x"),
            ],
        )
        return path

    def test_c9_flags_noncanonical_malformed_and_bad_checksum(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            profile = run_constraints(self._store_with_identifiers(directory))
            detail = profile["identifier_canonicalisation"]
            self.assertEqual(detail["values_checked"], 8)
            self.assertEqual(detail["issues"]["unicode_dash"], 1)
            self.assertEqual(detail["issues"]["malformed"], 1)
            self.assertEqual(detail["issues"]["invalid_checksum"], 1)
            # 3 value violations + 1 collision group.
            self.assertEqual(profile["by_constraint"]["C9"], 4)
            self.assertEqual(profile["constraints"], 9)

    def test_c9_collision_group_and_no_false_positive_on_shared_raw(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            profile = run_constraints(self._store_with_identifiers(directory))
            collisions = profile["identifier_canonicalisation"]["collisions"]
            self.assertEqual(len(collisions), 1)
            self.assertEqual(collisions[0]["canonical"], "10.1000/abc-def")
            self.assertEqual(
                collisions[0]["entity_ids"], ["work:ascii", "work:unicode"]
            )
            self.assertEqual(len(collisions[0]["raw_spellings"]), 2)

    def test_c9_is_deterministic_and_proposes_canonical_form(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._store_with_identifiers(directory)
            first = run_constraints(path)
            second = run_constraints(path)
            self.assertEqual(first["by_constraint"], second["by_constraint"])
            self.assertEqual(
                [v["violation_id"] for v in first["top_violations"]],
                [v["violation_id"] for v in second["top_violations"]],
            )
            explanations = " ".join(
                example["canonical"]
                for example in first["identifier_canonicalisation"]["examples"]
            )
            self.assertIn("10.1000/abc-def", explanations)


if __name__ == "__main__":
    unittest.main()
