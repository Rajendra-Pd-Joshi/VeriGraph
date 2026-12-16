# Deployment: PostgreSQL/pgvector + Docker Compose (Step 6.21)

## Surfaces

1. **Public read-only demo** — static site in `docs/` on GitHub Pages
   (`https://rajendra-pd-joshi.github.io/VeriGraph/`). Aggregate results
   and bounded examples only; no credentials, no raw snapshots.
2. **API + PostgreSQL package** — `docker-compose.yml` runs two services:
   - `db`: `pgvector/pgvector:pg16`, schema auto-applied from
     `deploy/db/init/001_schema.sql` on first start, data in the
     `verigraph-pgdata` volume, bound to `127.0.0.1` only.
   - `api`: the read-only FastAPI explorer (`Dockerfile`, non-root user,
     read-only filesystem, healthcheck), serving a SQLite graph mounted
     read-only at `/data/verigraph.sqlite`.

## Run

```bash
cp .env.example .env        # set POSTGRES_PASSWORD locally; never commit .env
# point VERIGRAPH_SQLITE in .env at a built graph, then:
docker compose up --build
curl http://127.0.0.1:8000/health
curl "http://127.0.0.1:8000/search?q=knowledge%20graph"
```

Compose refuses to start if `POSTGRES_PASSWORD` is unset — there is no
default credential anywhere in the package, and a test asserts that.

## Migrating the graph to PostgreSQL

```bash
# 1. Dry run: exact per-table counts + content checksums, writes nothing.
PYTHONPATH=src python scripts/migrate_to_postgres.py \
  --sqlite data/snapshots/<snapshot>/graph/verigraph.sqlite --dry-run

# 2. Apply: requires psycopg (pip install '.[deploy]') and the DSN in env.
VERIGRAPH_DATABASE_URL=postgresql://verigraph:<password>@127.0.0.1:5432/verigraph \
  PYTHONPATH=src python scripts/migrate_to_postgres.py \
  --sqlite data/snapshots/<snapshot>/graph/verigraph.sqlite --apply
```

The copy runs in foreign-key order, is idempotent
(`ON CONFLICT DO NOTHING`, so re-running inserts nothing twice), parses
JSON-text columns into JSONB (malformed JSON fails the migration rather
than landing as text), and verifies PostgreSQL row counts against the
dry-run plan before reporting success. A partial copy raises instead of
passing.

## Schema decisions

`src/verigraph/postgres.py` is the source of truth; the init SQL file is
generated from it and a test keeps them byte-identical. Beyond mirroring
the SQLite tables it adds:

- CHECK constraints: assertion status vocabulary, confidence in [0, 1],
  object-xor-literal, SHA-256 shape for payload/source-text hashes.
- A partial index on contested assertions (the review queue's hot path),
  trigram GIN on `canonical_name` for substring search, GIN on
  `identifiers` JSONB.
- `entity_embeddings(entity_id, model, source_text_sha256,
  embedding vector(384))` with an HNSW cosine index. The source-text
  hash makes stale embeddings detectable when a canonical name changes.

## Limitations (honest status)

- **The API still reads SQLite.** PostgreSQL is the migration target and
  schema, not yet the explorer's backend; wiring the explorer queries to
  PostgreSQL is the next deployment step, and no latency or scale claim
  is made for either store beyond the local SQLite timings in
  `reports/EXPLORER_PROFILE.md`.
- **`entity_embeddings` ships empty.** No encoder is wired up; 384 is a
  schema choice (common small-encoder size), not a populated index, and
  no semantic-search quality is claimed. `similar_entities_sql()` is
  parameterised and tested as SQL, not as retrieval quality.
- **Not load-tested, not hardened for the public internet.** Ports bind
  to localhost, there is no TLS, auth, rate limiting or backup story;
  this is a reproducible local/research deployment package.
- Docker was not available in the build VM for this step, so the package
  is verified by static invariant tests (pinned images, non-root,
  healthchecks, no committed credential, schema sync) and by the
  migration dry-run against the real graph — not by a live
  `docker compose up`. First live run should re-check `db` init and the
  `--apply` count verification.
