# Assertion and provenance store

Graph version 0 stores facts as assertions rather than overwriting entity fields.

Tables:

- `graph_versions` — immutable graph snapshots.
- `provenance_activities` — ingestion, matching, repair and review activities.
- `source_records` — source identity, retrieval time and payload checksum.
- `entities` — works, researchers, institutions, venues, topics, funders and affiliation strings.
- `assertions` — subject, predicate, object or literal, status, confidence, source record, activity, graph version and evidence.

Assertion statuses:

- `active` — currently accepted source assertion.
- `contested` — incompatible single-valued assertions from different sources.
- `unknown` — unresolved affiliation strings and candidate institution matches.
- Future repair versions will add `superseded` and `rejected` without deleting history.

SQLite is the local Phase A store. The schema uses portable types and JSON text for migration to PostgreSQL/pgvector in deployment.
