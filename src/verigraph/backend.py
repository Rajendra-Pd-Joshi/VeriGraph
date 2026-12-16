"""SQLite/PostgreSQL read-backend parity for the VeriGraph API (Step 6.31).

The explorer query functions are shared.  SQLite connections are opened
read-only; PostgreSQL connections run in a read-only transaction and use
an adapter that translates ``?`` placeholders to psycopg ``%s`` placeholders
and returns hybrid rows supporting both key and index access.

Live PostgreSQL verification is intentionally separate from parity tests:
fake-connection tests prove query translation and row shaping, while only
``verify_postgres`` against a real database can prove deployment.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from verigraph import explorer
from verigraph.embeddings import (
    MODEL_NAME,
    cosine,
    embedding_manifest,
    embedding_rows,
    encode_entity,
)
from verigraph.postgres import database_url, similar_entities_sql, validate_embedding


class HybridRow(dict):
    """Dict row that also supports positional access like sqlite3.Row."""

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class _PostgresCursor:
    def __init__(self, cursor: Any):
        self._cursor = cursor

    def fetchone(self) -> HybridRow | None:
        row = self._cursor.fetchone()
        return None if row is None else HybridRow(row)

    def fetchall(self) -> list[HybridRow]:
        return [HybridRow(row) for row in self._cursor.fetchall()]

    def __iter__(self) -> Iterator[HybridRow]:
        return iter(self.fetchall())


class PostgresConnectionAdapter:
    """DB-API-shaped read adapter over a psycopg connection."""

    dialect = "postgres"

    def __init__(self, connection: Any):
        self._connection = connection

    def execute(self, sql: str, params: Sequence[Any] = ()) -> _PostgresCursor:
        cursor = self._connection.cursor()
        cursor.execute(sql.replace("?", "%s"), tuple(params))
        return _PostgresCursor(cursor)

    def close(self) -> None:
        self._connection.close()


class SQLiteBackend:
    name = "sqlite"

    def __init__(self, path: Path):
        self.path = Path(path)
        self._embedding_cache: list[dict[str, Any]] | None = None

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = explorer.connect_readonly(self.path)
        try:
            yield connection
        finally:
            connection.close()

    def summary(self) -> dict[str, Any]:
        with self._connection() as connection:
            return explorer.graph_summary(connection)

    def search(self, query: str, entity_type: str | None = None,
               limit: int = 25) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return explorer.search_entities(
                connection, query, entity_type=entity_type, limit=limit
            )

    def entity(self, entity_id: str, limit: int = explorer.MAX_LIMIT) -> dict | None:
        with self._connection() as connection:
            return explorer.entity_detail(connection, entity_id, limit=limit)

    def neighbourhood(self, entity_id: str, depth: int = 1,
                      max_nodes: int = 60) -> dict | None:
        with self._connection() as connection:
            return explorer.neighbourhood(
                connection, entity_id, depth=depth, max_nodes=max_nodes,
                exclude_predicates=("cites",),
            )

    def contested(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return explorer.contested_queue(connection, limit=limit)

    def _rows(self, sql: str, params: Sequence[Any]) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return [dict(row) for row in connection.execute(sql, params)]

    def violations(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT constraint_id, severity, subject_id, assertion_ids_json, "
            "explanation, score, rank FROM violations ORDER BY rank LIMIT ?",
            (limit,),
        )

    def repairs(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT case_id, action, route, confidence, status "
            "FROM repair_proposals ORDER BY case_id LIMIT ?",
            (limit,),
        )

    def reviews(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT case_id, reason, status FROM review_queue "
            "ORDER BY case_id LIMIT ?",
            (limit,),
        )

    def similar(self, entity_id: str, limit: int = 10) -> list[dict[str, Any]] | None:
        detail = self.entity(entity_id, limit=1)
        if detail is None:
            return None
        entity = detail["entity"]
        if not entity["canonical_name"]:
            return []
        if self._embedding_cache is None:
            self._embedding_cache = embedding_rows(self.path)
        query = encode_entity(entity["entity_type"], entity["canonical_name"])
        with self._connection() as connection:
            metadata = {
                row["entity_id"]: dict(row)
                for row in connection.execute(
                    "SELECT entity_id, entity_type, canonical_name FROM entities"
                )
            }
        scored = []
        for row in self._embedding_cache:
            if row["entity_id"] == entity_id:
                continue
            item = metadata[row["entity_id"]]
            scored.append({
                **item,
                "cosine_similarity": cosine(query, row["embedding"]),
                "model": MODEL_NAME,
            })
        scored.sort(key=lambda item: (-item["cosine_similarity"], item["entity_id"]))
        return scored[:max(1, min(int(limit), explorer.MAX_LIMIT))]


class PostgresBackend:
    name = "postgres"

    def __init__(
        self,
        dsn: str | None = None,
        *,
        connection_factory: Callable[[], Any] | None = None,
    ):
        self._dsn = dsn
        self._connection_factory = connection_factory

    @contextmanager
    def _connection(self) -> Iterator[PostgresConnectionAdapter]:
        if self._connection_factory is not None:
            raw = self._connection_factory()
        else:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError(
                    "psycopg is not installed; install the deploy extra"
                ) from exc
            raw = psycopg.connect(
                self._dsn or database_url(), row_factory=dict_row,
                autocommit=False,
            )
            with raw.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
        adapter = PostgresConnectionAdapter(raw)
        try:
            yield adapter
        finally:
            adapter.close()

    def summary(self) -> dict[str, Any]:
        with self._connection() as connection:
            return explorer.graph_summary(connection)

    def search(self, query: str, entity_type: str | None = None,
               limit: int = 25) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return explorer.search_entities(
                connection, query, entity_type=entity_type, limit=limit
            )

    def entity(self, entity_id: str, limit: int = explorer.MAX_LIMIT) -> dict | None:
        with self._connection() as connection:
            return explorer.entity_detail(connection, entity_id, limit=limit)

    def neighbourhood(self, entity_id: str, depth: int = 1,
                      max_nodes: int = 60) -> dict | None:
        with self._connection() as connection:
            return explorer.neighbourhood(
                connection, entity_id, depth=depth, max_nodes=max_nodes,
                exclude_predicates=("cites",),
            )

    def contested(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return explorer.contested_queue(connection, limit=limit)

    def _rows(self, sql: str, params: Sequence[Any]) -> list[dict[str, Any]]:
        with self._connection() as connection:
            return [dict(row) for row in connection.execute(sql, params)]

    def violations(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT constraint_id, severity, subject_id, "
            "assertion_ids AS assertion_ids_json, explanation, score, rank "
            "FROM violations ORDER BY rank LIMIT ?",
            (limit,),
        )

    def repairs(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT case_id, action, route, confidence, status "
            "FROM repair_proposals ORDER BY case_id LIMIT ?",
            (limit,),
        )

    def reviews(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT case_id, reason, status FROM review_queue "
            "ORDER BY case_id LIMIT ?",
            (limit,),
        )

    def similar(self, entity_id: str, limit: int = 10) -> list[dict[str, Any]] | None:
        detail = self.entity(entity_id, limit=1)
        if detail is None:
            return None
        entity = detail["entity"]
        if not entity["canonical_name"]:
            return []
        vector = validate_embedding(
            encode_entity(entity["entity_type"], entity["canonical_name"])
        )
        literal = "[" + ",".join(repr(value) for value in vector) + "]"
        capped = max(1, min(int(limit), explorer.MAX_LIMIT)) + 1
        with self._connection() as connection:
            rows = [
                dict(row)
                for row in connection.execute(
                    similar_entities_sql().replace("%s", "?"),
                    (literal, MODEL_NAME, literal, capped),
                )
            ]
        return [
            {**row, "model": MODEL_NAME}
            for row in rows if row["entity_id"] != entity_id
        ][:capped - 1]


def backend_from_env(env: dict[str, str] | None = None) -> SQLiteBackend | PostgresBackend:
    values = env if env is not None else os.environ
    backend = values.get("VERIGRAPH_BACKEND", "sqlite").strip().casefold()
    if backend == "sqlite":
        return SQLiteBackend(
            Path(values.get("VERIGRAPH_DATABASE", "data/graph/verigraph.sqlite"))
        )
    if backend == "postgres":
        return PostgresBackend(database_url(values))
    raise RuntimeError("VERIGRAPH_BACKEND must be 'sqlite' or 'postgres'")


def embedding_population_plan(sqlite_path: Path) -> dict[str, Any]:
    rows = embedding_rows(sqlite_path)
    return {
        "mode": "dry-run",
        "source": str(sqlite_path),
        **embedding_manifest(rows),
        "writes": 0,
    }


def populate_embeddings(
    sqlite_path: Path,
    dsn: str | None = None,
    *,
    connection: Any | None = None,
    batch_size: int = 1000,
) -> dict[str, Any]:
    """Upsert lexical embeddings into PostgreSQL and verify the model count.

    A supplied connection is used as-is (tests); otherwise psycopg and
    ``VERIGRAPH_DATABASE_URL`` are required.  Existing rows for the same
    entity/model are updated, making reruns idempotent and stale source
    hashes replaceable.
    """
    rows = embedding_rows(sqlite_path)
    manifest = embedding_manifest(rows)
    close = False
    if connection is None:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError(
                "psycopg is not installed; install the deploy extra"
            ) from exc
        connection = psycopg.connect(dsn or database_url())
        close = True
    sql = (
        "INSERT INTO entity_embeddings "
        "(entity_id, model, source_text_sha256, embedding) "
        "VALUES (%s, %s, %s, %s::vector) "
        "ON CONFLICT (entity_id, model) DO UPDATE SET "
        "source_text_sha256 = EXCLUDED.source_text_sha256, "
        "embedding = EXCLUDED.embedding, created_at = now()"
    )
    try:
        with connection.cursor() as cursor:
            for start in range(0, len(rows), batch_size):
                batch = rows[start:start + batch_size]
                cursor.executemany(
                    sql,
                    [
                        (
                            row["entity_id"],
                            row["model"],
                            row["source_text_sha256"],
                            "[" + ",".join(repr(v) for v in row["embedding"]) + "]",
                        )
                        for row in batch
                    ],
                )
            cursor.execute(
                "SELECT COUNT(*) FROM entity_embeddings WHERE model = %s",
                (MODEL_NAME,),
            )
            verified = int(cursor.fetchone()[0])
        connection.commit()
    finally:
        if close:
            connection.close()
    if verified < len(rows):
        raise RuntimeError(
            f"PostgreSQL embedding count {verified} below expected {len(rows)}"
        )
    return {
        "mode": "apply",
        "source": str(sqlite_path),
        **manifest,
        "verified_rows": verified,
    }
