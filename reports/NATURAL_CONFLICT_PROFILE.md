# Natural-conflict benchmark profile (Step 6.16)

Built from the Phase A graph snapshot (OpenAlex + Crossref + ROR + Wikidata
expansion). Cases are real cross-source disagreements, **unlabelled** pending
human adjudication per `docs/ADJUDICATION_GUIDE.md`. No accuracy is claimed.

## Pool and sample

- Pool: 2,098 deduplicated natural-conflict cases
- Published stratified sample: 390 cases (cap 60/category; splits
  train 228 / validation 91 / test 71 by subject hash)
- Cases SHA-256:
  `8b4c9397936e9e1201f83aa4fa267603754471e6a23189145276a9ac2912ff91`

| Category | Pool | Sample |
|---|---:|---:|
| work_type_taxonomy | 801 | 60 |
| institution_name_variant | 494 | 60 |
| affiliation_unresolved | 403 | 60 |
| institution_inception_conflict | 250 | 60 |
| inactive_institution_affiliation | 56 | 56 |
| title_variant | 43 | 43 |
| publication_year_conflict | 38 | 38 |
| citation_temporal_anomaly | 13 | 13 |

## What the pool already shows (descriptive, not labelled truth)

- Work type is the dominant conflict (801 of 801 DOI-matched Crossref works
  disagree with OpenAlex on type), but most pairs are taxonomy equivalents
  such as `article` vs `journal-article`; the sample is stratified 30/30
  equivalent-candidate vs substantive so adjudication sees both. The
  equivalence flag is a heuristic, not a label.
- Title variants are often benign: 25 of 43 sampled titles are equal after
  markup/accent/punctuation normalisation (subtitle truncation and HTML
  markup account for much of the rest).
- Year conflicts are small: delta 1 year in 31 of 38 cases, 2 years in 6,
  3 years in 1 — consistent with online-first vs issue-year differences, but
  adjudication must confirm that per case.
- 403 of 1,144 affiliation strings have no chosen ROR candidate; these are
  the highest-value adjudication target because a wrong affiliation repair
  is a high-risk repair in the agent workflow.
- ROR vs Wikidata disagree on institution name (494, after normalisation)
  and inception/established year (250) often enough that neither source can
  be treated as automatic ground truth for the other.

## Limitations

Unlabelled; stratified sample is not prevalence-representative (use pool
counts); affiliation candidates are often name-less stub entities requiring
external ROR resolution; ROR/Wikidata comparisons cover only
Wikidata-linked institutions; work conflicts cover only DOI-matched works.
