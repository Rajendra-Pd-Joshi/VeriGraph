# Step 6.28 profile — source reliability, corroboration, conflict-aware abstention

## What changed

- Added `src/verigraph/reliability.py`: per-evidence-type source priors,
  cross-channel corroboration (work context, identifier validity via the
  Step 6.24/6.26 validators, identity consistency, corrupted-value
  endorsement penalty), decision bands (accept / accept-routed /
  fallback / abstain / no-evidence-routed), hard gates for
  non-canonical claimed identifiers and empty evidence claims, and a
  Beta-smoothed `source_reliability` scorer with Wilson lower bound.
- Added `scripts/evaluate_reliability.py` and
  `reports/reliability_results.json`, evaluating six methods over five
  scenarios (600 controlled cases each), plus an empirical per-source
  disagreement-exposure profile from the real graph (read-only).
- The expected repair is never consulted by corroboration; it is used
  only by the evaluation harness for scoring.

## Scenario results (600 cases each, synthetic)

| Scenario | Method | Exact | Human routing | Auto harmful |
|---|---|---:|---:|---:|
| Clean | Full hybrid | 100.0% | 33.3% | 0.0% |
| Clean | Reliability-aware | 100.0% | 33.3% | 0.0% |
| Ambiguous context | Full hybrid | 100.0% | 33.3% | 0.0% |
| Ambiguous context | Reliability-aware | 100.0% | 74.8% | 0.0% |
| Evidence dropout | Full hybrid | 0.0% | 100.0% | n/a (no auto) |
| Evidence dropout | Reliability-aware | 83.3% | 100.0% | n/a (no auto) |
| Misleading evidence | Full hybrid | 7.8% | 50.0% | 84.3% |
| Misleading evidence | Reliability-aware | 66.7% | 100.0% | n/a (no auto) |
| Combined ambiguous+misleading | Full hybrid | 0.0% | 50.0% | 100.0% |
| Combined ambiguous+misleading | Reliability-aware | 0.0% | 100.0% | n/a (no auto) |

Reading: corroboration costs nothing on clean cases, costs review effort
under ambiguous context (74.8% routed, exact preserved), recovers routed
proposals under dropout (83.3% exact, nothing auto-applied), and under
misleading evidence recovers the work-context repair rate (66.7%) with
zero auto-applied repairs instead of 84.3% harmful ones. When both
channels are corrupted at once, exact repair collapses to 0% — but the
system routes everything to humans rather than auto-applying harm.
Safety is preserved; accuracy is not, and that split is the honest
result.

Decision mix under misleading evidence: 400 fallbacks (all exact), 200
abstentions (wrong-affiliation and unsupported-assertion, where no
independent channel exists to fall back to). Under ambiguous context:
341 accepts, 259 accept-routed, no fallbacks or abstentions.

## Ablations (misleading / combined)

| Ablation | Misleading exact | Combined auto harmful | Interpretation |
|---|---:|---:|---|
| Prior-only (no corroboration) | 7.8% | 100.0% | Source priors alone cannot detect misleading evidence; identical failure to full hybrid. |
| No fallback (abstain on conflict) | 0.0% | n/a (no auto) | Fallback to the independent channel recovers all 400 recoverable cases. |
| No endorsement check | 58.5% | 100.0% | The corrupted-value endorsement penalty is load-bearing, especially when both channels are corrupted. |

## Empirical source profile (real graph, disagreement exposure)

Active vs contested assertions per source; `unknown` excluded from
reliability counts. This is disagreement exposure, not an error rate:
contested assertions exist only where sources are compared, so ROR and
Wikidata showing zero contested assertions reflects comparison surface,
not perfection (ROR also carries 12,393 unknown-status assertions).

| Source | Active | Contested | Unknown | Posterior mean | Wilson lower 95% |
|---|---:|---:|---:|---:|---:|
| OpenAlex | 80,179 | 882 | 0 | 0.989 | 0.988 |
| Crossref | 31,470 | 882 | 1,884 | 0.973 | 0.971 |
| ROR | 18,542 | 0 | 12,393 | 1.000 | 1.000 |
| Wikidata | 15,363 | 0 | 0 | 1.000 | 1.000 |

The symmetric 882 contested assertions on each of OpenAlex and Crossref
are the same disagreements seen from both sides; neither number says
which side is wrong. That adjudication is exactly what the natural-
conflict benchmark (Step 6.16/6.25) is waiting on.

## Limits

- Priors, weights, and thresholds are hand-set policy constants; the
  reliability score is not a calibrated probability (clean ECE 0.129,
  misleading ECE 0.400 — reported in the JSON, not hidden).
- Corroboration channels are those present in benchmark cases. Evidence
  fabricated consistently across all channels with canonical identifiers
  would still pass; no such adversarial source is modelled yet.
- All scenario numbers are deterministic transforms of the controlled
  benchmark — synthetic stress results, not real-world accuracy.
- Natural-conflict reliability is unmeasured until adjudication labels
  exist; applying corroboration to natural-conflict triage is Step 6.29.

Machine-readable results: `reports/reliability_results.json`.
