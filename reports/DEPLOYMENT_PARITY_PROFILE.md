# PostgreSQL / API parity profile (Step 6.31)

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

- SQLite backend summary: **96,696 entities**,
  **161,595 assertions**.
- SQLite search smoke results: **5**.
- SQLite similar-entity smoke results: **5**.
- Migration dry-run rows: **266,965**.
- Embedding population dry-run rows: **32,128**.
- Docker CLI available in build VM: **false**.
- `psql` available in build VM: **false**.
- PostgreSQL DSN present in runtime: **false**.

## Live PostgreSQL status

**not-run** — No VERIGRAPH_DATABASE_URL was present in the runtime, so no live PostgreSQL connection, migration apply, embedding population, or pgvector query was executed.

Fake-connection parity tests prove SQL translation and row shaping only.
They do not prove Docker startup, schema initialisation, pgvector index
behaviour, migration `--apply`, embedding population, or API latency.

## Limitations

- Live Docker/PostgreSQL remains unverified unless live_postgres.status is verified in this artefact.
- Fake-connection parity tests do not prove pgvector index behaviour or deployment startup.
- SQLite similar-entity search encodes named entities locally and is a correctness path, not a scale/latency claim.
- PostgreSQL similar-entity quality inherits the lexical-hash limitations from Step 6.30.
- No load test, TLS, authentication, rate limiting, or backup verification is claimed.
