# Component ablations and stress evaluation

Step 6.27 separates the effects bundled into VeriGraph's headline hybrid
score: provenance evidence, deterministic validation, and selective human
routing. It also adds deterministic stress transformations so the evaluation
does not stop at the clean controlled-corruption ceiling.

## Methods

- `rule_only` — work context and corrupted assertion only.
- `full_hybrid` — evidence-aware generation, provenance gate, and human
  routing for false-merge and wrong-affiliation repairs.
- `no_provenance` — generation without evidence; actionable proposals are
  blocked and converted to human-review abstentions.
- `no_validator` — evidence-aware generation without the provenance gate.
- `no_human_routing` — full proposals, but every actionable repair is marked
  auto-apply.
- `no_evidence_generation` — rule-only generation with full-system routing.

Evidence-aware generation now uses recorded provenance for every repair type,
not only affiliation: researcher identity, split targets, DOI, venue/year,
and explicit absence of supporting evidence.

## Stress scenarios

Expected repairs never change.

1. **Ambiguous context** — insert same-name/venue decoys, truncate false-merge
   context, replace work DOI/year with the corrupted value, or attach an
   unverified claim to an unsupported assertion. Provenance remains intact.
2. **Evidence dropout** — remove all provenance evidence.
3. **Misleading evidence** — replace evidence targets with decoys or corrupted
   values. This tests a crucial distinction: provenance presence is not
   provenance truth.

## Statistics

`reports/ablation_results.json` records, for every method and scenario:

- exact and action accuracy;
- human-routing and auto-apply coverage;
- auto-apply exact and harmful rates;
- routed exact accuracy and reviews per exact repair;
- expected calibration error and Brier score;
- 95% percentile bootstrap intervals resampling work clusters;
- failure taxonomy (`exact`, `abstained_no_change`, `wrong_action`,
  `wrong_target`);
- accuracy and routing by corruption type.

Clean-benchmark paired comparisons use an exact two-sided McNemar test.
Routing policies are compared at the same 200-case review budget:
uncertainty-plus-impact, confidence-only, and deterministic random.

## Interpretation limits

The clean benchmark remains synthetic and metadata-separable. A 100% score or
a bootstrap interval collapsed at 100% describes this benchmark, not the
world. Confidence values are hand-set policy scores rather than learned
probabilities. The validator ablation is a null result on clean deterministic
proposals; it does not measure protection against malformed LLM output.
Natural conflicts remain unlabelled, so no natural-conflict accuracy is
claimed.

Run it with:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_ablations.py
```
