-- VeriGraph PostgreSQL/pgvector schema (Step 6.21).
-- Generated from verigraph.postgres.SCHEMA_SQL; a test keeps them in sync.
-- Mounted into the postgres container init directory by docker-compose.yml.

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
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS source_records (
    source_record_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ,
    activity_id TEXT NOT NULL REFERENCES provenance_activities(activity_id),
    payload_sha256 TEXT NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    canonical_name TEXT,
    identifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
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
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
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
    proposal JSONB NOT NULL DEFAULT '{}'::jsonb,
    trace JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS review_queue (
    case_id TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS entity_embeddings (
    entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    model TEXT NOT NULL,
    source_text_sha256 TEXT NOT NULL CHECK (source_text_sha256 ~ '^[0-9a-f]{64}$'),
    embedding vector(384) NOT NULL,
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
