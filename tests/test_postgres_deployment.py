import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from verigraph.graph import GraphStore
from verigraph.postgres import (
    EMBEDDING_DIMENSION,
    SCHEMA_SQL,
    database_url,
    insert_sql,
    migration_plan,
    similar_entities_sql,
    validate_embedding,
)

ROOT = Path(__file__).resolve().parents[1]
SHA = "c" * 64


def build_db(directory: str) -> Path:
    path = Path(directory) / "graph.sqlite"
    store = GraphStore(path)
    work = store.add_entity("https://openalex.org/W1", "Work", "A Title")
    store.add_assertion(
        subject_id=work, predicate="title", literal_value="A Title",
        source_record_id="source:openalex:1",
        activity_id="activity:ingest-openalex",
    )
    store.add_assertion(
        subject_id=work, predicate="title", literal_value="Another Title",
        source_record_id="source:crossref:1",
        activity_id="activity:ingest-crossref",
    )
    store.finish(
        snapshot_id="test",
        activities=[
            (f"activity:ingest-{s}", "ingestion", s, "2026-01-01T00:00:00Z", {})
            for s in ("openalex", "crossref")
        ],
        source_records=[
            (f"source:{s}:1", s, "1", None, f"activity:ingest-{s}", SHA)
            for s in ("openalex", "crossref")
        ],
    )
    return path


class SchemaTests(unittest.TestCase):
    def test_schema_has_pgvector_and_guardrail_checks(self):
        self.assertIn("CREATE EXTENSION IF NOT EXISTS vector", SCHEMA_SQL)
        self.assertIn(f"vector({EMBEDDING_DIMENSION})", SCHEMA_SQL)
        self.assertIn("hnsw (embedding vector_cosine_ops)", SCHEMA_SQL)
        self.assertIn("gin_trgm_ops", SCHEMA_SQL)
        self.assertIn("'contested'", SCHEMA_SQL)
        self.assertIn("CHECK ((object_id IS NULL) != (literal_value IS NULL))", SCHEMA_SQL)
        self.assertIn("identifiers JSONB", SCHEMA_SQL)

    def test_init_sql_file_matches_module_schema(self):
        init = (ROOT / "deploy/db/init/001_schema.sql").read_text()
        self.assertTrue(init.endswith(SCHEMA_SQL))

    def test_insert_sql_is_parameterised_and_idempotent(self):
        sql = insert_sql("entities", ("entity_id", "entity_type", "identifiers_json"))
        self.assertIn("identifiers", sql)
        self.assertNotIn("identifiers_json", sql)
        self.assertIn("ON CONFLICT (entity_id) DO NOTHING", sql)
        self.assertEqual(sql.count("%s"), 3)

    def test_similar_entities_sql_binds_parameters(self):
        sql = similar_entities_sql()
        self.assertEqual(sql.count("%s"), 4)
        self.assertIn("<=>", sql)
        self.assertNotIn("{", sql)


class MigrationPlanTests(unittest.TestCase):
    def test_plan_counts_checksums_and_missing_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = build_db(tmp)
            plan = migration_plan(path)
            again = migration_plan(path)
            self.assertEqual(plan, again)  # deterministic
            self.assertEqual(plan["tables"]["entities"]["rows"], 1)
            self.assertEqual(plan["tables"]["assertions"]["rows"], 2)
            self.assertRegex(plan["tables"]["assertions"]["sha256"], r"^[0-9a-f]{64}$")
            # GraphStore-only fixture has no repair tables: reported, not raised.
            self.assertFalse(plan["tables"]["repair_proposals"]["present"])
            self.assertEqual(plan["tables"]["repair_proposals"]["rows"], 0)

    def test_plan_rejects_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            migration_plan(Path("/nonexistent/graph.sqlite"))


class EnvironmentTests(unittest.TestCase):
    def test_database_url_has_no_default(self):
        with self.assertRaises(RuntimeError):
            database_url({})
        with self.assertRaises(RuntimeError):
            database_url({"VERIGRAPH_DATABASE_URL": "sqlite:///x.db"})
        url = "postgresql://verigraph@localhost:5432/verigraph"
        self.assertEqual(database_url({"VERIGRAPH_DATABASE_URL": url}), url)

    def test_embedding_validation(self):
        self.assertEqual(len(validate_embedding([0.1] * EMBEDDING_DIMENSION)),
                         EMBEDDING_DIMENSION)
        with self.assertRaises(ValueError):
            validate_embedding([0.1] * 10)
        with self.assertRaises(ValueError):
            validate_embedding([0.0] * EMBEDDING_DIMENSION)


class DeploymentPackageTests(unittest.TestCase):
    def test_compose_requires_password_and_binds_localhost(self):
        compose = (ROOT / "docker-compose.yml").read_text()
        self.assertIn("pgvector/pgvector:pg16", compose)
        self.assertIn("${POSTGRES_PASSWORD:?", compose)
        self.assertIn("127.0.0.1:", compose)
        self.assertIn("service_healthy", compose)
        self.assertIn("read_only: true", compose)
        # No literal password assignment anywhere in the package.
        self.assertIsNone(
            re.search(r"^\s*POSTGRES_PASSWORD:\s*(?!\$\{)\S+", compose, re.M)
        )

    def test_dockerfile_runs_unprivileged_with_healthcheck(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertIn("FROM python:3.12-slim", dockerfile)
        self.assertIn("USER verigraph", dockerfile)
        self.assertIn("HEALTHCHECK", dockerfile)
        self.assertNotIn("OPENROUTER", dockerfile)

    def test_env_example_is_placeholder_only(self):
        env = (ROOT / ".env.example").read_text()
        for line in env.splitlines():
            if "=" in line and not line.startswith("#"):
                value = line.split("=", 1)[1]
                self.assertTrue(
                    value == "" or value.startswith("<") or "change-me" in value
                    or value in {"verigraph", "5432", "8000"},
                    f"non-placeholder value in .env.example: {line}",
                )


if __name__ == "__main__":
    unittest.main()
