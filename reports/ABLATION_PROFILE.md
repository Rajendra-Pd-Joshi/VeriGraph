# Step 6.27 profile — ablations, statistics, and stress scenarios

## What changed

- Hybrid generation now uses provenance evidence for all six repair types,
  not only wrong affiliation.
- Added component ablations for provenance, validation, human routing, and
  evidence-based generation.
- Added selective-prediction metrics, calibration diagnostics, work-cluster
  bootstrap intervals, exact McNemar tests, equal-budget routing-policy
  comparison, and a failure taxonomy.
- Added three deterministic stress scenarios: ambiguous context, evidence
  dropout, and misleading evidence.

## Clean controlled benchmark (600 cases)

| Method | Exact | Human routing | Auto harmful |
| --- | ---: | ---: | ---: |
| Rule-only | 83.3% | 16.7% | 0.0% |
| Full hybrid | 100.0% | 33.3% | 0.0% |
| No provenance | 0.0% | 100.0% | n/a (no auto repairs) |
| No validator | 100.0% | 33.3% | 0.0% |
| No human routing | 100.0% | 0.0% | 0.0% |
| No evidence generation | 83.3% | 33.3% | 0.0% |

Full hybrid versus rule-only has 100 discordant pairs, all favouring hybrid;
exact McNemar p = 1.58e-30 on this synthetic benchmark. Rule-only's
work-cluster bootstrap 95% interval is 79.4–86.6%; full hybrid collapses at
100–100%, which is a benchmark ceiling rather than a real-world certainty.

Full-hybrid confidence calibration is imperfect by design: ECE 0.125 and
Brier score 0.0171. The confidence values are policy scores, not learned
probabilities.

At the same 200-case review budget, uncertainty-plus-impact and
confidence-only select the same false-merge and wrong-affiliation cases.
Deterministic random routing spreads reviews across all types. All policies
have 100% routed and auto exact accuracy on the clean benchmark, so routing
quality cannot be distinguished there.

## Stress results

| Scenario | Full hybrid exact | Rule-only exact | Interpretation |
| --- | ---: | ---: | --- |
| Ambiguous context, evidence intact | 100.0% | 0.0% | Provenance rescues every repair type when context is decoyed or corrupted. |
| Evidence dropout | 0.0% | 83.3% | The provenance gate abstains on all 600 cases; safety is bought with total loss of automation. |
| Misleading evidence | 7.8% | 66.7% | False provenance is actively harmful: full hybrid follows decoy evidence, with an 84.3% harmful rate among auto-applied repairs. |

The misleading-evidence result is the most important new finding. VeriGraph
currently verifies that evidence exists and is structurally usable; it does
not yet verify that evidence itself is trustworthy, current, or corroborated.
Source-reliability scoring, cross-source agreement checks, and conflict-aware
abstention are therefore higher-value next work than another clean-benchmark
feature.

## Limits

- Stress cases are deterministic transformations of controlled cases, not
  labelled natural conflicts.
- The no-validator ablation does not measure malformed-LLM protection.
- Bootstrap intervals cannot correct benchmark-construction bias.
- No live LLM baseline or natural-conflict accuracy is claimed.

Machine-readable results: `reports/ablation_results.json`.
