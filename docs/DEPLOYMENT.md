# Deployment: PostgreSQL/pgvector + Docker Compose (Steps 6.21/6.31)

## Surfaces

1. **Public read-only demo** — static site in `docs/` on GitHub Pages
   (`https://rajendra-pd-joshi.github.io/VeriGraph/`). Aggregate results
   and bounded examples only; no credentials, no raw snapshots.
2. **API + PostgreSQL package** — `docker-compose.yml` runs two services:
   - `db`: `pgvector/pgvector:pg16`, schema auto-applied from
     `deploy/db/init/001_schema.sql` on first start, data in the
     `verigraph-pgdata` volume, bound to `127.0.0.1` only.
   - `api`: the read-only FastAPI explorer (`Dockerfile`, non-root user,
     read-only filesystem, healthcheck), using the PostgreSQL backend by
     default in Compose. SQLite remains an explicit fallback backend.

## Run

```bash
cp .env.example .env        # set POSTGRES_PASSWORD locally; never commit .env
# point VERIGRAPH_SQLITE in .env at a built graph, then:
docker compose up --build
curl http://127.0.0.1:8000/health
curl "http://127.0.0.1:8000/search?q=knowledge%20graph"
curl "http://127.0.0.1:8000/similar?entity_id=<entity-id>&limit=10"
```

Backend selection is explicit:

- `VERIGRAPH_BACKEND=postgres` + `VERIGRAPH_DATABASE_URL` for PostgreSQL.
- `VERIGRAPH_BACKEND=sqlite` + `VERIGRAPH_DATABASE` for the local graph.

There is no silent fallback from PostgreSQL to SQLite.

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

Embedding population is separate and idempotent:

```bash
PYTHONPATH=src python scripts/populate_embeddings.py   --sqlite data/snapshots/<snapshot>/graph/verigraph.sqlite --dry-run
VERIGRAPH_DATABASE_URL=postgresql://verigraph:<password>@127.0.0.1:5432/verigraph   PYTHONPATH=src python scripts/populate_embeddings.py   --sqlite data/snapshots/<snapshot>/graph/verigraph.sqlite --apply
PYTHONPATH=src python scripts/verify_deployment.py   --sqlite data/snapshots/<snapshot>/graph/verigraph.sqlite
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

- **Live Docker/PostgreSQL verified in GitHub Actions CI #7**
  (commit `3669940`, 2026-12-16): Compose started PostgreSQL/pgvector
  plus the API, `/health` passed, a small CI fixture was inserted, the
  `vector`/`pg_trgm` extensions and HNSW index were checked, and
  `/search` plus pgvector `/similar` succeeded. Full-graph migration
  `--apply` and embedding population remain gated because raw snapshots
  are not in Git.
- **Parity tests are not deployment proof.** Fake-connection tests verify
  placeholder translation, JSONB shaping, `ILIKE`, read-only intent and
  upsert SQL; they do not prove schema initialisation, HNSW behaviour,
  startup ordering, or latency.
- **Embeddings are lexical, not pretrained semantics.** Step 6.30's
  384-dimension signed-hash encoder can populate `entity_embeddings`
  without credentials, but retrieval quality is surface-form similarity.
- **Not load-tested, not hardened for the public internet.** Ports bind
  to localhost, there is no TLS, auth, rate limiting or backup story;
  this is a reproducible local/research deployment package.
