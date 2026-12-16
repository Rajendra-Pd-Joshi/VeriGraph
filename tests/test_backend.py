import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.backend import (  # noqa: E402
    PostgresBackend,
    SQLiteBackend,
    backend_from_env,
    embedding_population_plan,
    populate_embeddings,
)
from verigraph.graph import GraphStore  # noqa: E402
from tests.test_explorer import build_db  # noqa: E402


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=()):
        self.connection.calls.append((sql, tuple(params)))
        if "FROM entities" in sql and "ILIKE" in sql:
            self.rows = [{
                "entity_id": "https://openalex.org/W1",
                "entity_type": "Work",
                "canonical_name": "Knowledge Graph",
                "identifiers_json": {"doi": "10.1/example"},
            }]
        elif "COUNT(*) FROM entity_embeddings" in sql:
            self.rows = [(self.connection.embedding_count,)]
        else:
            self.rows = []

    def executemany(self, sql, rows):
        rows = list(rows)
        self.connection.calls.append((sql, rows))
        self.connection.embedding_count += len(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self):
        self.calls = []
        self.embedding_count = 0
        self.committed = False
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class BackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = build_db(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sqlite_backend_parity_surface(self):
        backend = SQLiteBackend(self.db)
        self.assertEqual(backend.summary()["entities"], 3)
        self.assertEqual(
            backend.search("provenance")[0]["entity_id"],
            "https://openalex.org/W1",
        )
        self.assertTrue(backend.entity("https://openalex.org/W1")["has_contested"])
        self.assertEqual(backend.contested()[0]["subject_id"],
                         "https://openalex.org/W1")
        similar = backend.similar("https://openalex.org/W1", limit=2)
        self.assertLessEqual(len(similar), 2)
        self.assertTrue(all("cosine_similarity" in row for row in similar))

    def test_backend_from_env_is_explicit(self):
        sqlite_backend = backend_from_env(
            {"VERIGRAPH_BACKEND": "sqlite", "VERIGRAPH_DATABASE": str(self.db)}
        )
        self.assertEqual(sqlite_backend.name, "sqlite")
        postgres_backend = backend_from_env({
            "VERIGRAPH_BACKEND": "postgres",
            "VERIGRAPH_DATABASE_URL": "postgresql://u@localhost/db",
        })
        self.assertEqual(postgres_backend.name, "postgres")
        with self.assertRaises(RuntimeError):
            backend_from_env({"VERIGRAPH_BACKEND": "mysql"})

    def test_postgres_adapter_translates_placeholders_and_jsonb(self):
        fake = FakeConnection()
        backend = PostgresBackend(connection_factory=lambda: fake)
        results = backend.search("knowledge", entity_type="Work", limit=5)
        self.assertEqual(results[0]["identifiers"], {"doi": "10.1/example"})
        sql, params = fake.calls[0]
        self.assertIn("ILIKE %s", sql)
        self.assertIn("identifiers AS identifiers_json", sql)
        self.assertNotIn("?", sql)
        self.assertEqual(params[-1], 5)
        self.assertTrue(fake.closed)

    def test_embedding_population_plan_and_fake_apply(self):
        plan = embedding_population_plan(self.db)
        self.assertEqual(plan["mode"], "dry-run")
        self.assertEqual(plan["rows"], 3)
        fake = FakeConnection()
        result = populate_embeddings(self.db, connection=fake)
        self.assertEqual(result["verified_rows"], 3)
        self.assertTrue(fake.committed)
        sql, rows = fake.calls[0]
        self.assertIn("ON CONFLICT (entity_id, model) DO UPDATE", sql)
        self.assertIn("%s::vector", sql)
        self.assertEqual(len(rows), 3)


if __name__ == "__main__":
    unittest.main()
