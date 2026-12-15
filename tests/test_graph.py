import sqlite3
import tempfile
import unittest
from pathlib import Path

from verigraph.graph import GraphStore


class GraphStoreTests(unittest.TestCase):
    def test_contested_assertions_keep_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph.sqlite"
            store = GraphStore(path)
            work = store.add_entity("work:1", "Work", "Title")
            store.add_assertion(
                subject_id=work,
                predicate="publication_year",
                literal_value=2024,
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
            profile = store.finish(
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
            self.assertEqual(profile["statuses"], {"contested": 2})
            self.assertEqual(profile["provenance_coverage"], 2)
            connection = sqlite3.connect(path)
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM graph_versions").fetchone()[0],
                1,
            )


if __name__ == "__main__":
    unittest.main()
