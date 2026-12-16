# Reliability triage for natural conflicts and downstream QA

Step 6.29 applies Step 6.28's reliability/corroboration ideas where
there is no ground truth: the 390 unlabelled natural-conflict cases
(Step 6.16) and downstream QA over the real assertion store
(Step 6.19). Triage orders human adjudication and ranks contested
values; it never predicts an adjudication label, auto-closes a case,
chooses an affiliation candidate, or settles a contested QA answer.
`accuracy_claimable` is `false` in every output, because 0/390 natural
cases are labelled.

## Value support

Assertions are grouped by claimed value. Support combines *distinct*
sources as `1 − prod(1 − w)` — repeated assertions from one source add
nothing — scaled by the best assertion-status factor (active 1.0,
contested 0.85, unknown 0.60) and, for unresolved affiliations, by
candidate-name similarity to the affiliation string (unnamed stub
candidates score zero similarity). A non-canonical object identifier
caps support below the leader threshold.

Source weights are shrunk disagreement-exposure posteriors from the
Step 6.28 empirical profile, `w = 0.50 + 0.40 · posterior` (max 0.90):
OpenAlex 0.8956, Crossref 0.8891, ROR 0.9000, Wikidata 0.8999.
Shrinkage matters: ROR/Wikidata posteriors sit near 1.0 only because
they have almost no contested comparison surface, so an unshrunk weight
would manufacture confidence from absence of disagreement. Even shrunk,
OpenAlex and Crossref nearly tie — contested-value margins are near
zero, and exactly tied rankings are flagged (`leader_tied`) rather than
presented as evidence-ordered.

## Triage bands

| Band | Meaning | Suggested action |
|---|---|---|
| `benign_variant_candidate` | Category-aware variant signal: taxonomy-equivalent work types, normalised-equal/near-identical titles or institution names, one-year publication/inception deltas, one-year citation deltas | Batch-review last; still needs a label |
| `corroborated_leader` | One value corroborated by ≥2 distinct sources with support ≥0.85 and margin ≥0.20 — or, for affiliations, one candidate name matching the affiliation string (similarity ≥0.90, margin ≥0.15) | Review the suggested leader first; not a label, not chosen |
| `balanced_conflict` | Values are evenly matched — most commonly one source per value, where weight differences are disagreement exposure, not evidence | Adjudicate with external evidence |
| `insufficient_corroboration` | No value can be corroborated (e.g. affiliation candidates are unnamed stubs) | Seek an independent source first |
| `needs_external_evidence` | Resolution needs evidence outside the graph (affiliation/closure dates for inactive institutions) | Resolve from dates/history/primary record |
| `identifier_risk` | A claimed object identifier is non-canonical or malformed | Fix/verify the identifier before adjudicating values |

Priority is a transparent band base (identifier risk 0.90 …
benign candidate 0.15) plus `0.10 · entropy` of the support
distribution; the adjudication queue sorts by priority descending with
`case_id` as deterministic tie-break.

## Results (390 cases)

Balanced conflict 165, benign-variant candidate 113, needs external
evidence 56 (all inactive-institution affiliations), insufficient
corroboration 55 (all unresolved affiliations), corroborated leader
exactly 1 (a "Vector Institute" affiliation whose candidate name
matches exactly), identifier risk 0. Mean margin 0.0096, mean entropy
0.8216. The headline finding is structural: natural conflicts almost
never contain multi-source corroboration for one value — each value is
typically asserted by a single source — so reliability weighting
cannot manufacture a leader, and honest triage is mostly "balanced,
adjudicate" or "probably benign, batch-review".

Ablations confirm the bands are rule-driven, not weight-driven:
uniform source weights and status-blind scoring each agree with the
full policy on 100% of bands. Leave-one-source-out over 582 trials
(citation-temporal and inactive-institution cases excluded — their
assertions are auxiliary context) flips the band in 90.2% of trials
and the leader in 55.2%: removing one side of a two-source conflict
mechanically changes the triage, which is the fragility finding, not
an error rate.

## Downstream QA

`reliability_aware_answer` keeps `provenance_aware` behaviour by design
(answer active, flag contested, abstain unknown-only) and adds the
support-ranked candidate list with sources and margin. Over 2,081
questions it matches provenance-aware behaviour/exact (1.000, gold
derived from assertion statuses — answering behaviour, not factual
accuracy) with 0.0 unsupported-claim rate, versus naive-first at 0.769
exact and 0.401 unsupported. All 281 contested questions rank the full
contested value set (coverage 1.000), mean contested margin is 0.0056,
and 0 contested questions have a large (≥0.20) margin — there is no
case where reliability ranking would even tempt settling a contest as
fact. All 200 unknown-only questions abstain while showing ranked
candidates for a human; candidate values are never claimed.

## Limits

- No labels, no accuracy: bands order adjudication, they do not
  replace it. Benign-variant candidates are heuristics, not
  `both_acceptable` labels.
- Support assumes distinct sources corroborate; sources can share
  upstream errors.
- Affiliation ranking only works where candidates are named
  (111/592 candidate assertions); the rest score zero similarity.
- QA gold derives from assertion statuses; ranking coverage is not
  factual accuracy.

```bash
PYTHONPATH=src .venv/bin/python scripts/evaluate_reliability_triage.py \
  --database data/snapshots/<snapshot>/graph/verigraph.sqlite
```
