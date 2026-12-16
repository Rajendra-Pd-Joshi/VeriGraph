# Embedding / ML baseline and ablations (Step 6.17)

## Question

Can a learned model predict the correct repair action, and which signals
does it actually need? This baseline exists to measure that — and to expose
how regular the controlled-corruption benchmark is — not to claim
real-world repair accuracy.

## Method

- **Task:** predict the repair action (`merge` / `split` / `replace` /
  `reject`) for a corrupted assertion. A deterministic resolver
  (`resolve_target`) then fills the target (nearest author name for merge,
  `merged_researcher_ids` for split, work DOI/year/venue or evidence
  institution for replace), so exact-repair accuracy is comparable with the
  rule-only / hybrid baselines. Target selection is credited to the
  resolver, not the model.
- **Embeddings:** TF-IDF over word unigrams + character 3–4-grams of the
  work title, object name, literal value, author names and venue names.
  Vocabulary (4,000 features) and IDF are fitted on the **train split
  only** (390 cases); validation (107) and test (103) are only scored.
- **Classifiers:** nearest class centroid (cosine) over the embeddings,
  and multinomial logistic regression (deterministic full-batch gradient
  descent, NumPy, 400 epochs, lr 0.8, L2 1e-4).
- **Structured features:** predicate, object/subject ID scheme,
  presence of object name / literal, literal-year mismatch, author/venue
  counts, object-name matches an author/venue, evidence count, and two
  corruption artefacts (`#duplicate` suffix, `merged_researcher_ids`).

## Leakage discipline

`case_type`, `expected_repair`, `split` and `case_id` are never features.
Evidence *type strings* (e.g. `original_affiliation`) are excluded by
default because they nearly encode the label; one ablation adds them back
as an explicit leakage check. Corruption artefacts are isolated so they
can be ablated. `case_type` is read only after prediction, for per-type
error analysis.

## Ablations

`predicate_only`, `structured_only`, `text_embedding_centroid`,
`text_only_logreg`, `text_plus_structured` (both classifiers),
`no_predicate`, `no_corruption_artefacts`,
`hard_no_predicate_artefacts_schemes`, and
`with_evidence_types_LEAKAGE_CHECK`. Full numbers:
`reports/ml_baseline_results.json`; summary: `reports/ML_BASELINE_PROFILE.md`.

## Reproduce

```bash
.venv/bin/python scripts/run_ml_baseline.py
PYTHONPATH=src .venv/bin/python -m unittest tests.test_ml_baseline -v
```

No LLM, no network, no pretrained weights. The only added dependency is
NumPy (declared in `pyproject.toml`).
