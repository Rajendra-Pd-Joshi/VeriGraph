# ML baseline profile (Step 6.17)

Run: `scripts/run_ml_baseline.py` on the 600-case controlled-corruption
benchmark. Fit on train (390) only; validation 107, test 103.
Machine-readable results: `reports/ml_baseline_results.json`.

| Config | Val action | Val exact | Test action | Test exact | Test macro-F1 | Routed @0.60 (test) |
|---|---|---|---|---|---|---|
| predicate_only | 0.804 | 0.804 | 0.835 | 0.835 | 0.663 | 0.320 |
| structured_only | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| text_embedding_centroid | 0.664 | 0.664 | 0.563 | 0.563 | 0.517 | 1.000 |
| text_only_logreg | 0.486 | 0.486 | 0.553 | 0.553 | 0.282 | 0.650 |
| text_plus_structured | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| text_plus_structured_centroid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| no_predicate | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| no_corruption_artefacts | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| hard_no_predicate_artefacts_schemes | 0.944 | 0.944 | 0.903 | 0.903 | 0.918 | 0.097 |
| with_evidence_types_LEAKAGE_CHECK | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |

## What this actually shows

1. **The synthetic benchmark is metadata-separable.** Structured features
   alone reach 1.000 exact-repair accuracy on validation and test, and
   stay at 1.000 without the predicate or without the two corruption
   artefacts. Only when predicate, artefacts *and* ID schemes are all
   removed does accuracy drop (test 0.903; the remaining errors are
   `identifier_error` cases predicted as `split`). This is a property of
   how the corruptions were generated, not evidence of real-world repair
   ability — the same ceiling already seen for the hybrid baseline.
2. **The predicate alone is already strong** (test 0.835); its only errors
   are `false_merge` cases predicted as `merge`, because both share the
   `authored_by` predicate.
3. **Text embeddings alone are weak** (test action accuracy 0.563 centroid,
   0.553 logistic). Titles/names carry little action signal; the centroid
   model's confidence is so low that 100% of test cases would route to a
   human at a 0.60 threshold. Embeddings are therefore not a substitute
   for structured provenance signals here.
4. **Evidence-type leakage adds nothing measurable** because the default
   feature set is already at ceiling; the check confirms the headline
   numbers do not depend on it.

## Limitations

- Controlled corruption is far more regular than natural cross-source
  conflict; near-ceiling scores must not be quoted as repair accuracy on
  real data. The Step 6.16 natural-conflict benchmark is still
  unlabelled, so this baseline is unevaluated there.
- Exact-repair accuracy credits the deterministic target resolver for
  target selection; the ML model predicts only the action.
- Single deterministic split (the benchmark's hash split); no
  cross-validation, no pretrained embeddings, no hyperparameter search.
