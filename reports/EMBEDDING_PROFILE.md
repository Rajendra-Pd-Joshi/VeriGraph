# Lexical embedding / candidate-retrieval profile (Step 6.30)

Step 6.30 wires a deterministic local encoder into the existing
384-dimension `entity_embeddings` contract. The model is
`verigraph-lexical-hash-384-v1`: signed feature hashing of word unigrams/bigrams and
character 3–5-grams. It is **not** a pretrained semantic embedding model
and needs no external credential.

## Graph population profile

- Named entities encoded: **32,128**
- Dimension: **384**
- Deterministic row/vector manifest SHA-256: `241d13038dcd9bd7077b71a08b8047b71395cc85a6b5f8ca674c48187dfb8a4a`
- Encoded text: entity type + canonical name only; IDs and identifiers are
  excluded to prevent label leakage.

The population path is exercised here as a deterministic dry-run/manifest.
Writing rows to PostgreSQL is Step 6.31 and is only claimed if a live
database run actually verifies it.

## Retrieval evaluation

Candidate pool: **3,047** entities from
**1,522** non-contested Step 6.24 merge-proposal
components. Each query removes its own entity; relevant items are other
entities in the same strong-identifier component. Components are split
deterministically 60/20/20. Headline rows below are the test split.

### Natural variant names

| Method | Queries | Recall@1 | Recall@5 | Recall@10 | MRR | Median rank |
|---|---:|---:|---:|---:|---:|---:|
| Lexical hash 384 | 54 | 0.889 | 0.944 | 0.981 | 0.908 | 1.0 |
| Token Jaccard | 54 | 0.870 | 0.944 | 0.944 | 0.902 | 1.0 |
| Char-trigram Jaccard | 54 | 0.926 | 1.000 | 1.000 | 0.951 | 1.0 |

### Transformed exact names (synthetic perturbation)

| Method | Queries | Recall@1 | Recall@5 | Recall@10 | MRR | Median rank |
|---|---:|---:|---:|---:|---:|---:|
| Lexical hash 384 | 544 | 0.893 | 0.961 | 0.974 | 0.918 | 1.0 |
| Token Jaccard | 544 | 0.879 | 0.947 | 0.965 | 0.910 | 1.0 |
| Char-trigram Jaccard | 544 | 0.892 | 0.939 | 0.954 | 0.911 | 1.0 |

## Interpretation

The useful claim is narrow: a reproducible local lexical vector can rank
likely duplicate/variant entities for human review and can populate the
pgvector schema without credentials. It does not establish semantic
understanding, full-graph recall, or merge correctness.

## Limitations

- Silver labels come from shared strong identifiers in Step 6.24 merge proposals, not human adjudication; proposals remain unapplied.
- The encoder is lexical feature hashing, not a pretrained semantic embedding model; synonyms and cross-language aliases are only captured when surface forms overlap.
- Candidate pool is limited to entities already in merge-proposal components, so Recall@k is not full-graph candidate-generation recall.
- Transformed exact-name queries are synthetic perturbations, reported separately and not treated as natural alias evidence.
- Hash collisions at 384 dimensions can create false similarity; scores are ranking signals for review, not merge decisions.
