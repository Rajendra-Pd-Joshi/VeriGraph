# Step 6.25 profile — adjudication workflow

**What did not happen:** no human labels exist yet (0/390), no accuracy is
claimable on the natural-conflict benchmark, GitHub main is still Step 6.13
(`68304e6`) and the Step 6.14 push approval is still pending, so this step
is local-only like Steps 6.14–6.24. No LLM calls (no `OPENROUTER_API_KEY`
in the runtime environment).

## Built

- `src/verigraph/adjudication.py` — deterministic assignment (balanced
  primary + stratified double-labelled overlap), blind CSV sheets, strict
  CSV/JSONL label import, merge with per-category Cohen's kappa, confusion
  pairs, coverage by category/split, disagreement queue, resolver and
  finalize-as-contested paths, label application back onto cases.
- `scripts/adjudicate.py` — `assign` and `merge` subcommands.
- `data/adjudication/assignment_adjudicator_{a,b}.csv` — blank blind sheets
  (249 and 258 rows; 117 overlap cases, 4–18 per category), SHA-256 in
  `reports/adjudication_status.json`.
- `docs/ADJUDICATION_WORKFLOW.md`, `tests/test_adjudication.py` (8 tests).

## Verified

- Merge exercised end-to-end on the real blank sheets: 507 blank rows,
  0 labelled, kappa `null`, `accuracy_claimable: false` — the honest
  empty state, not a fabricated agreement number.
- Tests cover determinism/balance/stratification, blindness, strict import
  rejection (invalid label, missing rationale, unknown case), consensus vs
  disagreement queue, resolution, finalize-as-contested, zero-label state,
  and that applied labels pass `validate_adjudication`.

## Limitations

- `adjudicator_a`/`adjudicator_b` are placeholder slots; rename to real
  adjudicators before labelling so provenance is meaningful.
- Agreement is estimable only on the 117-case overlap; the smallest
  category (citation temporal anomaly) contributes 4 overlap cases, so its
  kappa will be noisy and must be reported with its n.
- Single-adjudicator labels are final by design, not verified truth.
