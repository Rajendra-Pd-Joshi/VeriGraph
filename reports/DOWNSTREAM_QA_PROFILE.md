# Downstream QA + source-attribution profile (Step 6.19)

Snapshot: `verigraph-phase-a-20261215T180352Z` (local SQLite graph,
git-ignored). Run 2026-12-16 with `scripts/evaluate_downstream_qa.py`;
full numbers in `reports/downstream_qa_results.json`. No LLM calls
(no OpenRouter key in runtime environment).

## Setup

2,081 deterministic questions (seed `verigraph-downstream-qa-v1`), nine
types, contested subjects oversampled: gold behaviour is answer 1,600 ·
flag-contested 281 · abstain 200. Headline rates are therefore **not**
population rates over the graph.

## Results

| Strategy | Behaviour acc. | Exact acc. | Unsupported claims | Citation coverage | Source-set recall |
|---|---:|---:|---:|---:|---:|
| provenance_aware | 1.000 | 1.000 | 0.000 | 0.904 | 1.000 |
| naive_first (status-blind) | 0.769 | 0.769 | 0.401 | 1.000 | 0.864 |
| no_citation | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |

Provenance-aware perfection is conformance by construction (gold comes
from the same statuses it respects) — it is a harness check, not an
accuracy claim. Citation coverage is 0.904 rather than 1.0 because the
200 correct abstentions cite nothing.

The informative column is the status-blind consumer:

- It answers **every** candidate-institution question (200/200) with
  unresolved `unknown` candidates presented as fact — unsupported-claim
  rate 1.000 on that type, and the main driver of the 0.401 overall rate
  (multi-valued candidate lists inflate the claimed-value denominator).
- On contested single-valued questions it silently picks one side:
  exact 0.500 on work_type (200 of 400 sampled subjects contested),
  0.823 on title, 0.840 on publication year.
- Even where its value is right, citing only the first source loses
  attribution: source-set recall 0.864 overall (0.57 for DOI, 0.67 for
  title/year, where two sources typically assert the value).
- Citation precision is 1.000 for both citing strategies: citations
  point at real assertions. The failure mode is not fabricated citations,
  it is citing a contested/unknown assertion as if it were settled.

## Leave-one-source-out (cross-source consistency)

Works asserted by both OpenAlex and Crossref:

| Predicate | Works | Exact agreement | Normalised agreement | Flagged contested in store |
|---|---:|---:|---:|---:|
| title | 801 | 0.944 | 0.971 | 0.054 |
| publication_year | 796 | 0.952 | 0.952 | 0.048 |

So ~5% of doubly-asserted works genuinely disagree across sources on
title/year, and the store's contested flag covers that disagreement
(same share). Title disagreement is partly cosmetic: normalising case,
punctuation and Unicode raises agreement from 0.944 to 0.971, which
suggests a normalisation-aware title constraint would cut false
contested flags. Agreement is consistency, not truth — both sources can
share an upstream error.

## Interpretation limits

Gold is status-derived; contested oversampling skews headline rates;
no LLM QA is evaluated yet. What this step establishes: (1) a reusable
downstream harness with attribution metrics, (2) quantified harm from
status-blind consumption, concentrated exactly where the status model
exists (unknown candidates, contested single values), and (3) real
cross-source disagreement rates for title/year. See
`docs/DOWNSTREAM_QA.md`.
