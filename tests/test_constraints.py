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


if __name__ == "__main__":
    unittest.main()
