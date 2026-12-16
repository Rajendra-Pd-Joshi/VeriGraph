# Lexical embeddings and candidate retrieval (Step 6.30)

## What was built

`src/verigraph/embeddings.py` implements
`verigraph-lexical-hash-384-v1`, a deterministic local encoder for the
existing PostgreSQL/pgvector `entity_embeddings.embedding vector(384)`
contract.

- Input text: entity type + canonical name.
- Features: word unigrams, word bigrams, character 3–5-grams, initials,
  surname/last-token and a weak entity-type feature.
- Projection: signed SHA-256 feature hashing into 384 dimensions.
- Normalisation: L2, so cosine similarity is a dot product.
- Fitted parameters: none.
- External credentials/services: none.
- Pretrained semantic model: **no**. This is lexical similarity in vector
  form, useful for duplicate/variant candidate generation and review
  ranking. It should not be described as semantic understanding.

Identifiers and entity IDs are intentionally excluded from encoded text.
They are strong resolution evidence and including them would leak the
labels used for evaluation.

## Population contract

`embedding_rows(db_path)` reads named entities from the SQLite graph and
returns rows with:

- `entity_id`
- `model = verigraph-lexical-hash-384-v1`
- `source_text_sha256`
- `embedding` with exactly 384 finite, non-zero-vector values

`embedding_manifest(rows)` records row count and a deterministic SHA-256
over entity IDs, source-text hashes and rounded vectors. Step 6.30
profiles this population path; Step 6.31 owns writing/verifying rows in
PostgreSQL.

## Evaluation

`scripts/evaluate_embeddings.py` evaluates leave-one-entity-out candidate
retrieval over non-contested Step 6.24 merge-proposal components:

- Candidate pool: entities in merge-proposal components.
- Query entity removed from the pool.
- Relevant items: other entities in the same strong-identifier component.
- Natural variant-name components reported separately.
- Exact-name components queried only after deterministic transformation
  (initialisation, middle-token removal, or surname-first reorder).
- Contested shared-identifier components excluded.
- Component-level deterministic 60/20/20 split.
- Baselines: token Jaccard and character-trigram Jaccard.
- Metrics: Recall@1/5/10, MRR, median and mean first-relevant rank.

Recorded results are in `reports/embedding_results.json`; the human
summary is `reports/EMBEDDING_PROFILE.md`.

## Limitations

- Silver labels are shared-identifier merge proposals, not human labels.
- Candidate pool is proposal entities only, not the full graph.
- Surface-form overlap drives the score; synonyms, translations and
  aliases with little overlap may rank poorly.
- 384-dimension hashing has collisions.
- Retrieval rank is a review signal, never an automatic merge decision.
