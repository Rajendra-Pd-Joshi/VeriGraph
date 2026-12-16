# Deployment profile (Step 6.21)

PostgreSQL/pgvector schema, SQLite→PostgreSQL migration tooling, and a
Docker Compose package (db + read-only API). No LLM calls (no OpenRouter
key in the runtime environment). No new evaluation numbers.

## Migration dry-run against the real graph

Source: `data/snapshots/verigraph-phase-a-20261215T180352Z/graph/verigraph.sqlite`
(read-only). `scripts/migrate_to_postgres.py --dry-run`, 2026-12-16:

| Table | Rows | Content SHA-256 (prefix) |
|---|---:|---|
| graph_versions | 1 | `6d224cc3167e` |
| provenance_activities | 4 | `3c2b9bf5b31d` |
| source_records | 6,499 | `06f6ef3467c3` |
| entities | 96,696 | `35f4232c158e` |
| assertions | 161,595 | `960a515e9538` |
| constraints | 8 | `696d53278afd` |
| violations | 1,362 | `ff0a28370b7a` |
| repair_proposals | 600 | `ca22e8a13a39` |
| review_queue | 200 | `1fa6a73a4a5a` |
| **Total** | **266,965** | |

Checksums hash rows in primary-key order, so the plan is deterministic
and an `--apply` run can be verified against it. Counts match the
Step 6.20 explorer summary (96,696 entities, 161,595 assertions).

## What is verified / not verified

- Verified: schema invariants and init-SQL sync, parameterised
  idempotent inserts, deterministic dry-run plan on fixture and real
  graph, no-default-DSN behaviour, embedding dimension/zero-vector
  validation, Compose/Dockerfile invariants (pinned
  `pgvector/pgvector:pg16` + `python:3.12-slim`, required password with
  no default, localhost binding, healthchecks, non-root, read-only API
  filesystem), placeholder-only `.env.example`.
- Not verified: a live `docker compose up` or `--apply` copy — Docker
  and PostgreSQL are not available in the build VM. The apply path is
  code-complete with post-copy count verification, but its first live
  run is still owed. `entity_embeddings` is empty by design (no encoder
  yet); the API still reads SQLite.
