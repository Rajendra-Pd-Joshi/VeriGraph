# Adjudication guide — natural-conflict benchmark

Goal: turn unlabelled natural conflicts into defensible labels without
forcing false certainty. A case that competent adjudicators could reasonably
disagree on is a finding, not a failure.

## Labels

Assign exactly one label per case, referring to assertion order as presented
(`first` / `second` are the shuffled order in the case file, not a source):

- `first_correct` — first assertion is correct, the competing one is wrong.
- `second_correct` — second assertion is correct, the competing one is wrong.
- `both_acceptable` — both are acceptable (taxonomy equivalents, subtitle or
  markup variants, name variants, online-first vs issue year where both
  dates are real). Prefer this over picking a winner on taste.
- `both_wrong` — neither assertion is correct. Rationale required; state the
  correct value if known.
- `insufficient_evidence` — available evidence cannot decide. Do not guess.
- `contested` — evidence exists but reasonable adjudicators disagree (e.g.
  founding vs charter vs merger year). Rationale required.
- `not_a_conflict` — extraction artefact; the assertions do not actually
  disagree about the same thing.

For `affiliation_unresolved` cases with many candidates, `first_correct` /
`second_correct` do not apply directly: label `both_acceptable` only if a
candidate clearly matches and record its ROR id in the rationale;
`insufficient_evidence` if no candidate can be confirmed; `both_wrong` if
the correct institution is absent from the candidates.

## Procedure

1. Two adjudicators label independently, without seeing each other's labels
   or any model prediction. Source provenance is visible (it is part of the
   evidence), but assertion order is shuffled so source identity does not
   map to a fixed label.
2. Check primary evidence where feasible (publisher page / DOI landing page
   for works; institution's own site or ROR record for institutions) rather
   than trusting either source's reputation. Record what was checked in the
   rationale for `both_wrong` and `contested`.
3. Report inter-annotator agreement (Cohen's kappa,
   `verigraph.natural_conflicts.cohens_kappa`) per category before resolving
   disagreements. Low kappa in a category means the category definition —
   not the adjudicators — needs fixing first.
4. Resolve disagreements by discussion; if discussion does not converge,
   the final label is `contested`, not a coin flip.
5. Validate with `validate_adjudication`: every label needs an adjudicator;
   `both_wrong` and `contested` need a rationale.

## Reporting rules

- Headline accuracy is computed only over decisively adjudicated cases
  (`first_correct`, `second_correct`, `both_acceptable`, `both_wrong`,
  `not_a_conflict`).
- Always report alongside it: labelled coverage, `contested` count,
  `insufficient_evidence` count, and kappa. An accuracy without coverage is
  not a result.
- Never merge these numbers with controlled-corruption results; they measure
  different things (known-truth repair vs real-world disagreement).
- Category prevalence comes from the manifest pool counts, not the
  stratified sample.
