# Adjudication workflow — from blank sheets to defensible labels

Step 6.25 operationalises the [adjudication guide](ADJUDICATION_GUIDE.md).
The natural-conflict benchmark (390 cases) is still **unlabelled**; this
workflow is how human labels get in without contaminating them.

## Assignment

```bash
PYTHONPATH=src python scripts/adjudicate.py assign \
    --adjudicators adjudicator_a,adjudicator_b --overlap 0.3
```

- Deterministic (seed `verigraph-adjudication-v1`): same inputs, same sheets,
  byte for byte; SHA-256 of each sheet is recorded in
  `reports/adjudication_status.json`.
- Every case gets one primary adjudicator (loads balanced to within one
  primary each). A stratified 30% overlap — sampled within each category —
  gets a second, different adjudicator, so Cohen's kappa is estimable per
  category, not only overall. Current plan: 117 overlap cases
  (4–18 per category), sheet loads 249 and 258 rows.
- Sheets are blind: assertion evidence and source provenance are visible
  (they are part of the evidence), but the other adjudicator's labels and
  any model prediction never appear. `label` and `rationale` start blank.
- `adjudicator_a`/`adjudicator_b` are slots, not people. Rename them to real
  adjudicator ids before labelling; the id is recorded with every label.

## Labelling and import

Fill `label` (one of the seven guide labels) and `rationale` in the CSV.
`both_wrong` and `contested` require a rationale. Partially filled sheets
are fine — blank rows are counted, not treated as errors.

```bash
PYTHONPATH=src python scripts/adjudicate.py merge \
    --sheets data/adjudication/assignment_adjudicator_a.csv \
             data/adjudication/assignment_adjudicator_b.csv \
    --out-cases data/natural_conflicts/cases_adjudicated.jsonl
```

Import is strict: unknown `case_id`, invalid label, missing adjudicator,
missing required rationale, or a conflicting duplicate (same case, same
adjudicator, different label) are reported as errors and the record is
excluded. Nothing is silently dropped, overwritten or guessed.

## Merge, agreement, disagreements

The merge report contains:

- coverage: final-labelled fraction overall, per category and per split;
- agreement on the double-labelled overlap only: observed agreement and
  Cohen's kappa, overall and per category, plus confusion pairs
  (which label pairs adjudicators actually confuse);
- a disagreement queue: cases whose adjudicators differ, with both labels.
  These are **not** averaged and not final.

Disagreements are resolved by discussion. Supply resolutions as JSON
(`{case_id: {label, resolver, rationale}}`) via `--resolutions`, or — only
after discussion genuinely fails to converge — pass `--finalize-contested`
to record them as `contested` with basis `unresolved_after_discussion`,
per the guide. Consensus and single-adjudicator labels are final by design;
that is a workflow decision, not verified truth, and the report says so.

## Reporting rules (unchanged)

No accuracy may be quoted from this benchmark until labels exist,
disagreements are resolved, and coverage + kappa are reported alongside.
`accuracy_claimable` in the merge output is `false` until then. Current
status: **0 of 390 labelled**; sheets are blank and ready.
