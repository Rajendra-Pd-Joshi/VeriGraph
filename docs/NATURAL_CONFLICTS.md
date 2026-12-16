# Natural-conflict benchmark (Step 6.16)

The controlled-corruption benchmark measures repair against known ground
truth, but its evidence is cleaner than reality. This benchmark is the
complement: real disagreements observed in the integrated graph, extracted
with full assertion provenance and left **unlabelled** until human
adjudication (see `docs/ADJUDICATION_GUIDE.md`).

A conflict is not an error. Two sources can disagree because one is wrong,
because both are acceptable renderings (taxonomy, subtitle, transliteration),
because they record different events (online-first vs issue year, founding vs
charter year), or because the evidence is insufficient. Treating every
conflict as a labelled error would fabricate ground truth, so this benchmark
never does that.

## Categories

| Category | What disagrees |
|---|---|
| `work_type_taxonomy` | OpenAlex vs Crossref work type for the same DOI-matched work |
| `title_variant` | OpenAlex vs Crossref title |
| `publication_year_conflict` | OpenAlex vs Crossref publication year |
| `affiliation_unresolved` | Affiliation string with no single chosen ROR candidate |
| `citation_temporal_anomaly` | Work cites a later-dated work |
| `inactive_institution_affiliation` | Affiliation points to an inactive ROR record |
| `institution_name_variant` | ROR name vs Wikidata label for a `same_as`-linked institution |
| `institution_inception_conflict` | ROR established year vs Wikidata inception year |

## Sampling

Extraction finds the full pool; the published set is a deterministic
stratified sample (seed `verigraph-natural-conflicts-v1`, cap 60 per
category, hash-ranked within category). `work_type_taxonomy` is additionally
stratified half taxonomy-equivalent-candidate / half substantive, because
equivalent pairs dominate the pool and would otherwise drown the substantive
conflicts. The sample is therefore **not prevalence-representative**; pool
counts in `data/natural_conflicts/manifest.json` preserve true prevalence.
Splits are 60/20/20 by subject hash, so one subject stays in one split.

Each case carries triage `features` (e.g. `taxonomy_equivalent_candidate`,
`title_similarity`, `year_delta`, `name_similarity`). These are heuristics to
help adjudicators and sampling — they are not labels and must not be scored
as predictions of themselves.

Assertion order inside a case is deterministically shuffled, so neither
source systematically occupies the "first" slot that adjudication labels
refer to. Provenance (`source`, `source_record_id`, `assertion_id`) stays
attached to every assertion.

## Known limitations

- Cases are unlabelled: **no repair accuracy may be quoted** from this
  benchmark until adjudication is complete and reported with coverage.
- Affiliation candidates are often stub entities (ROR id only, no name in
  the graph); adjudicators may need to resolve the ROR id externally.
- ROR/Wikidata name and inception comparisons only cover institutions linked
  by a ROR-supplied Wikidata id, which biases that subset.
- Title/year/work-type conflicts only appear where Crossref matched an
  OpenAlex work by DOI, so unmatched works contribute no cases.

## Rebuild

```bash
PYTHONPATH=src python3 scripts/build_natural_conflicts.py \
  --database <snapshot>/graph/verigraph.sqlite \
  --ror-organizations <snapshot>/ror/organizations.jsonl
```

Scoring (`verigraph.natural_conflicts.score_predictions`) counts only
decisively adjudicated cases in headline accuracy; `contested` and
`insufficient_evidence` cases are reported separately, never silently scored
as model errors, and unlabelled coverage is always reported.
