"""PostgreSQL / pgvector deployment target for the VeriGraph assertion store.

Step 6.21. SQLite remains the Phase A system of record and the API's
read backend. This module is the migration path to the deployment store
promised in the specification (PostgreSQL + pgvector, Docker Compose):

- ``SCHEMA_SQL`` mirrors the SQLite tables in ``verigraph.graph`` plus the
  constraint/violation/repair/review tables, with JSONB instead of JSON
  text, CHECK constraints for assertion status and the object-xor-literal
  invariant, trigram search on canonical names, and an
  ``entity_embeddings`` table (pgvector, HNSW cosine index).
- ``migration_plan()`` reads a SQLite graph read-only and returns exact
  per-table row counts and deterministic content checksums, so a dry run
  can be verified before anything is written anywhere.
- ``apply_migration()`` performs the copy with psycopg (optional
  ``deploy`` extra, imported lazily) in foreign-key order, idempotently
  (``ON CONFLICT DO NOTHING``), then re-counts every table in PostgreSQL
  and refuses to report success unless counts match the source plan.

Honesty constraints: Step 6.30 provides a deterministic local lexical
encoder for the 384-dimension column, but this module does not by itself
prove live pgvector rows exist; population/verification is Step 6.31, and
no pretrained semantic-search quality is claimed. The DSN is read only from the
``VERIGRAPH_DATABASE_URL`` environment variable; there is no default
password anywhere in this module.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Sequence

EMBEDDING_DIMENSION = 384

# Copy order respects foreign keys: parents before children.
TABLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("graph_versions", ("version", "snapshot_id", "created_at", "description")),
    (
        "provenance_activities",
        ("activity_id", "activity_type", "agent", "started_at", "details_json"),
    ),
    (
        "source_records",
        (
            "source_record_id",
            "source",
            "external_id",
            "retrieved_at",
            "activity_id",
            "payload_sha256",
        ),
    ),
    (
        "entities",
        (
            "entity_id",
            "entity_type",
            "canonical_name",
            "identifiers_json",
            "first_seen_version",
        ),
    ),
    (
        "assertions",
        (
            "assertion_id",
            "subject_id",
            "predicate",
            "object_id",
            "literal_value",
            "status",
            "confidence",
            "source_record_id",
            "activity_id",
            "graph_version",
            "evidence_json",
        ),
    ),
    ("constraints", ("constraint_id", "name", "severity", "description")),
    (
        "violations",
        (
            "violation_id",
            "constraint_id",
            "severity",
            "subject_id",
            "assertion_ids_json",
            "explanation",
            "score",
            "rank",
        ),
    ),
    (
        "repair_proposals",
        (
            "case_id",
            "action",
            "route",
            "confidence",
            "status",
            "proposal_json",
            "trace_json",
        ),
    ),
    ("review_queue", ("case_id", "reason", "status")),
)

# JSON-text columns in SQLite that become JSONB in PostgreSQL. The target
# column drops the ``_json`` suffix; values are parsed, never string-cast,
# so malformed JSON fails the migration instead of landing as text.
JSON_COLUMNS = {
    "details_json": "details",
    "identifiers_json": "identifiers",
    "evidence_json": "evidence",
    "assertion_ids_json": "assertion_ids",
    "proposal_json": "proposal",
    "trace_json": "trace",
}

SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS graph_versions (
    version INTEGER PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provenance_activities (
    activity_id TEXT PRIMARY KEY,
    activity_type TEXT NOT NULL,
    agent TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    details JSONB NOT NULL DEFAULT '{{}}'::jsonb
);
CREATE TABLE IF NOT EXISTS source_records (
    source_record_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ,
    activity_id TEXT NOT NULL REFERENCES provenance_activities(activity_id),
    payload_sha256 TEXT NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{{64}}$')
);
CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    canonical_name TEXT,
    identifiers JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    first_seen_version INTEGER NOT NULL REFERENCES graph_versions(version)
);
CREATE TABLE IF NOT EXISTS assertions (
    assertion_id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES entities(entity_id),
    predicate TEXT NOT NULL,
    object_id TEXT REFERENCES entities(entity_id),
    literal_value TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'contested', 'unknown', 'superseded', 'rejected')),
    confidence DOUBLE PRECISION CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    source_record_id TEXT NOT NULL REFERENCES source_records(source_record_id),
    activity_id TEXT NOT NULL REFERENCES provenance_activities(activity_id),
    graph_version INTEGER NOT NULL REFERENCES graph_versions(version),
    evidence JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    CHECK ((object_id IS NULL) != (literal_value IS NULL))
);
CREATE TABLE IF NOT EXISTS constraints (
    constraint_id TEXT PRIMARY KEY,
    name TEXT,
    severity TEXT,
    description TEXT
);
CREATE TABLE IF NOT EXISTS violations (
    violation_id TEXT PRIMARY KEY,
    constraint_id TEXT NOT NULL REFERENCES constraints(constraint_id),
    severity TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    assertion_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    explanation TEXT NOT NULL,
    score DOUBLE PRECISION NOT NULL,
    rank INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS repair_proposals (
    case_id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    route TEXT NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    status TEXT NOT NULL,
    proposal JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    trace JSONB NOT NULL DEFAULT '{{}}'::jsonb
);
CREATE TABLE IF NOT EXISTS review_queue (
    case_id TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS entity_embeddings (
    entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    model TEXT NOT NULL,
    source_text_sha256 TEXT NOT NULL CHECK (source_text_sha256 ~ '^[0-9a-f]{{64}}$'),
    embedding vector({EMBEDDING_DIMENSION}) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (entity_id, model)
);

CREATE INDEX IF NOT EXISTS assertions_subject_idx ON assertions(subject_id, predicate);
CREATE INDEX IF NOT EXISTS assertions_object_idx ON assertions(object_id, predicate);
CREATE INDEX IF NOT EXISTS assertions_status_idx ON assertions(status);
CREATE INDEX IF NOT EXISTS assertions_contested_idx
    ON assertions(subject_id, predicate) WHERE status = 'contested';
CREATE INDEX IF NOT EXISTS entities_type_idx ON entities(entity_type);
CREATE INDEX IF NOT EXISTS entities_name_trgm_idx
    ON entities USING gin (canonical_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS entities_identifiers_idx
    ON entities USING gin (identifiers);
CREATE INDEX IF NOT EXISTS entity_embeddings_hnsw_idx
    ON entity_embeddings USING hnsw (embedding vector_cosine_ops);
""".strip() + "\n"


def database_url(env: dict[str, str] | None = None) -> str:
    """Return the PostgreSQL DSN from the environment, or raise.

    There is deliberately no fallback DSN: a deployment that forgets to
    configure the database must fail loudly, not connect somewhere with a
    baked-in credential.
    """
    url = (env if env is not None else os.environ).get("VERIGRAPH_DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "VERIGRAPH_DATABASE_URL is not set; refusing to guess a database DSN"
        )
    if not url.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("VERIGRAPH_DATABASE_URL must be a postgresql:// DSN")
    return url


def _connect_readonly(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(f"SQLite graph not found: {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _row_checksum(rows: Iterable[Sequence[Any]]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        digest.update(
            json.dumps(list(row), ensure_ascii=False, default=str).encode("utf-8")
        )
        digest.update(b"\n")
    return digest.hexdigest()


def migration_plan(sqlite_path: Path) -> dict[str, Any]:
    """Exact per-table counts + content checksums for a SQLite graph.

    Read-only and deterministic: rows are hashed in primary-key order, so
    two runs over the same file produce byte-identical plans. Tables that
    a given snapshot does not have (older graphs) are reported as
    ``present: false`` with zero rows instead of raising.
    """
    connection = _connect_readonly(Path(sqlite_path))
    try:
        existing = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        tables: dict[str, Any] = {}
        for table, columns in TABLES:
            if table not in existing:
                tables[table] = {"present": False, "rows": 0, "sha256": None}
                continue
            rows = connection.execute(
                f"SELECT {', '.join(columns)} FROM {table} ORDER BY {columns[0]}"
            ).fetchall()
            tables[table] = {
                "present": True,
                "rows": len(rows),
                "sha256": _row_checksum(rows),
            }
        return {
            "source": str(sqlite_path),
            "embedding_dimension": EMBEDDING_DIMENSION,
            "tables": tables,
            "total_rows": sum(t["rows"] for t in tables.values()),
        }
    finally:
        connection.close()


def _convert(column: str, value: Any) -> Any:
    if column in JSON_COLUMNS and isinstance(value, str):
        return json.loads(value) if value else {}
    return value


def insert_sql(table: str, columns: Sequence[str]) -> str:
    target = [JSON_COLUMNS.get(c, c) for c in columns]
    placeholders = ", ".join(["%s"] * len(columns))
    return (
        f"INSERT INTO {table} ({', '.join(target)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({target[0]}) DO NOTHING"
    )


def apply_migration(
    sqlite_path: Path, dsn: str | None = None, batch_size: int = 1000
) -> dict[str, Any]:
    """Copy a SQLite graph into PostgreSQL and verify row counts.

    Requires the optional ``psycopg`` dependency (``pip install
    '.[deploy]'``). Idempotent: re-running inserts nothing twice. Raises
    if post-copy counts differ from the source plan — a partial copy is
    never reported as success.
    """
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:  # pragma: no cover - exercised via message test
        raise RuntimeError(
            "psycopg is not installed; install the deploy extra: pip install '.[deploy]'"
        ) from exc

    plan = migration_plan(sqlite_path)
    source = _connect_readonly(Path(sqlite_path))
    inserted: dict[str, int] = {}
    try:
        with psycopg.connect(dsn or database_url()) as target:
            with target.cursor() as cursor:
                cursor.execute(SCHEMA_SQL)
                for table, columns in TABLES:
                    if not plan["tables"][table]["present"]:
                        inserted[table] = 0
                        continue
                    rows = source.execute(
                        f"SELECT {', '.join(columns)} FROM {table} "
                        f"ORDER BY {columns[0]}"
                    ).fetchall()
                    converted = [
                        tuple(
                            Jsonb(v) if isinstance(v, (dict, list)) else v
                            for v in (
                                _convert(c, value)
                                for c, value in zip(columns, row)
                            )
                        )
                        for row in rows
                    ]
                    before = _count(cursor, table)
                    for start in range(0, len(converted), batch_size):
                        cursor.executemany(
                            insert_sql(table, columns),
                            converted[start : start + batch_size],
                        )
                    inserted[table] = _count(cursor, table) - before
            target.commit()
            with target.cursor() as cursor:
                verified = {
                    table: _count(cursor, table) for table, _ in TABLES
                }
    finally:
        source.close()

    mismatches = {
        table: {"source": plan["tables"][table]["rows"], "postgres": verified[table]}
        for table, _ in TABLES
        if verified[table] < plan["tables"][table]["rows"]
    }
    if mismatches:
        raise RuntimeError(f"PostgreSQL row counts below source plan: {mismatches}")
    return {"plan": plan, "inserted": inserted, "verified_counts": verified}


def _count(cursor: Any, table: str) -> int:
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    return int(cursor.fetchone()[0])


def validate_embedding(vector: Sequence[float]) -> list[float]:
    """Validate an embedding before it is stored; dimension is schema-fixed."""
    values = [float(v) for v in vector]
    if len(values) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"embedding has {len(values)} dimensions, schema requires "
            f"{EMBEDDING_DIMENSION}"
        )
    if not any(values):
        raise ValueError("embedding is the zero vector; cosine distance is undefined")
    return values


def similar_entities_sql() -> str:
    """Parameterised cosine-similarity query over ``entity_embeddings``.

    The query vector, model name and limit are bound parameters — never
    interpolated. Entity status is not a property of an entity, so callers
    must still surface assertion status (Step 6.19/6.20 guardrail) when
    presenting anything about a returned entity.
    """
    return (
        "SELECT e.entity_id, e.entity_type, e.canonical_name, "
        "1 - (ee.embedding <=> %s::vector) AS cosine_similarity "
        "FROM entity_embeddings ee "
        "JOIN entities e ON e.entity_id = ee.entity_id "
        "WHERE ee.model = %s "
        "ORDER BY ee.embedding <=> %s::vector "
        "LIMIT %s"
    )
