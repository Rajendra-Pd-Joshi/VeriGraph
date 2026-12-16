#!/usr/bin/env python3
"""Record Step 6.31 backend/deployment verification without inventing a live run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from verigraph.backend import (  # noqa: E402
    PostgresBackend,
    SQLiteBackend,
    embedding_population_plan,
)
from verigraph.postgres import migration_plan  # noqa: E402


def _profile(result: dict) -> str:
    live = result["live_postgres"]
    limitations = "\n".join(f"- {item}" for item in result["limitations"])
    return f"""# PostgreSQL / API parity profile (Step 6.31)

## Implemented

- Shared explorer query layer over SQLite and PostgreSQL backends.
- Explicit backend selection with `VERIGRAPH_BACKEND=sqlite|postgres`.
- PostgreSQL read-only transaction, parameter translation, JSONB
  identifier handling and `ILIKE` search.
- `/similar` endpoint: SQLite computes lexical-hash cosine locally;
  PostgreSQL uses the pgvector cosine operator over `entity_embeddings`.
- Idempotent embedding population upsert with post-write count verification
  when a live database is supplied.
- Docker Compose API defaults to the PostgreSQL backend; SQLite remains an
  explicit fallback.

## Recorded local verification

- SQLite backend summary: **{result['sqlite_backend']['summary']['entities']:,} entities**,
  **{result['sqlite_backend']['summary']['assertions']:,} assertions**.
- SQLite search smoke results: **{result['sqlite_backend']['search_results']}**.
- SQLite similar-entity smoke results: **{result['sqlite_backend']['similar_results']}**.
- Migration dry-run rows: **{result['migration_plan']['total_rows']:,}**.
- Embedding population dry-run rows: **{result['embedding_plan']['rows']:,}**.
- Docker CLI available in build VM: **{str(result['environment']['docker_cli']).lower()}**.
- `psql` available in build VM: **{str(result['environment']['psql_cli']).lower()}**.
- PostgreSQL DSN present in runtime: **{str(result['environment']['database_url_present']).lower()}**.

## Live PostgreSQL status

**{live['status']}** — {live['detail']}

Fake-connection parity tests prove SQL translation and row shaping only.
They do not prove Docker startup, schema initialisation, pgvector index
behaviour, migration `--apply`, embedding population, or API latency.

## Limitations

{limitations}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", required=True, type=Path)
    args = parser.parse_args()

    backend = SQLiteBackend(args.sqlite)
    summary = backend.summary()
    search = backend.search("knowledge graph", limit=5)
    similar_seed = search[0]["entity_id"] if search else None
    similar = backend.similar(similar_seed, limit=5) if similar_seed else []
    plan = migration_plan(args.sqlite)
    embedding_plan = embedding_population_plan(args.sqlite)

    dsn_present = bool(os.environ.get("VERIGRAPH_DATABASE_URL"))
    live: dict = {
        "status": "not-run",
        "detail": (
            "No VERIGRAPH_DATABASE_URL was present in the runtime, so no "
            "live PostgreSQL connection, migration apply, embedding "
            "population, or pgvector query was executed."
        ),
    }
    if dsn_present:
        try:
            postgres = PostgresBackend()
            postgres_summary = postgres.summary()
            live = {
                "status": "verified",
                "detail": "PostgreSQL backend summary query succeeded.",
                "summary": postgres_summary,
                "summary_matches_sqlite": postgres_summary == summary,
            }
        except Exception as exc:  # report type only; never leak DSN/details
            live = {
                "status": "failed",
                "detail": f"PostgreSQL verification failed ({type(exc).__name__}).",
            }

    result = {
        "evaluation": "verigraph-postgres-api-parity",
        "version": "0.1.0",
        "sqlite_backend": {
            "summary": summary,
            "search_results": len(search),
            "similar_seed_present": similar_seed is not None,
            "similar_results": len(similar or []),
        },
        "migration_plan": {
            "total_rows": plan["total_rows"],
            "tables": plan["tables"],
            "embedding_dimension": plan["embedding_dimension"],
        },
        "embedding_plan": embedding_plan,
        "environment": {
            "docker_cli": shutil.which("docker") is not None,
            "psql_cli": shutil.which("psql") is not None,
            "database_url_present": dsn_present,
        },
        "live_postgres": live,
        "limitations": [
            "Live Docker/PostgreSQL remains unverified unless live_postgres.status is verified in this artefact.",
            "Fake-connection parity tests do not prove pgvector index behaviour or deployment startup.",
            "SQLite similar-entity search encodes named entities locally and is a correctness path, not a scale/latency claim.",
            "PostgreSQL similar-entity quality inherits the lexical-hash limitations from Step 6.30.",
            "No load test, TLS, authentication, rate limiting, or backup verification is claimed.",
        ],
    }
    output = ROOT / "reports" / "deployment_parity_results.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    profile = ROOT / "reports" / "DEPLOYMENT_PARITY_PROFILE.md"
    profile.write_text(_profile(result), encoding="utf-8")
    print(json.dumps({
        "sqlite_entities": summary["entities"],
        "migration_rows": plan["total_rows"],
        "embedding_rows": embedding_plan["rows"],
        "live_postgres": live["status"],
        "results_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
