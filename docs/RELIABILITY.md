# Source reliability, corroboration, and conflict-aware abstention

Step 6.27 found the system's sharpest weakness: replacing provenance
evidence with decoys or corrupted values dropped hybrid exact repair to
7.8%, and 84.3% of auto-applied repairs were harmful. Provenance presence
was being treated as provenance truth. Step 6.28 adds the missing check:
an evidence-backed repair may auto-apply only when the evidence claim is
corroborated by independent channels.

## Corroboration channels

`verigraph.reliability.corroborate(case)` scores the evidence claim
against channels already present in the case. It never reads the expected
repair.

| Channel | Signal |
|---|---|
| Source prior | Hand-set prior per evidence type (0.80–0.90 for recorded source evidence, 0.20–0.25 for unverified claims). Policy constants, not learned probabilities. |
| Work context | Does the work record independently support the claim — evidence researcher/venue among the work's authors/venues, claimed DOI/year equal to the work's, or an unsupported assertion carrying no supporting evidence? Set claims (split targets) are all-or-nothing. |
| Identifier validity | Claimed DOI/ORCID/ROR/OpenAlex identifiers validated with the Step 6.24/6.26 canonicalisers and checksums. Weakest link wins: one invalid identifier contaminates the claim. |
| Identity consistency | Name agreement between the evidence entity and the matching work-context entity; a same-name entity with a different identifier is a contradiction. |
| Corrupted-value endorsement | Evidence that simply endorses the corrupted value it should repair (claimed DOI/year/venue/institution equals the corrupted assertion) is penalised heavily — genuine repair evidence disagrees with the corruption. |

Score = 0.35·prior + 0.35·work + 0.15·validity + 0.15·identity
− 0.35 if endorsing the corrupted value, clipped to [0, 1]. Two hard
gates apply regardless of score: a non-canonical claimed identifier can
never auto-accept (cf. constraint C9), and evidence carrying no usable
claim is never trusted.

## Decision bands

- **accept** (≥ 0.70) — corroborated; normal routing (high-risk repair
  types still go to a human).
- **accept_routed** (0.50–0.70) — evidence outweighs the conflict against
  it, but a channel disagrees, so a human sees the proposal.
- **fallback** (< 0.50) — evidence rejected; the independent work-context
  proposal is offered instead, always human-routed.
- **abstain** (< 0.50, no independent proposal) — `no_change` to a human.
- **no evidence** — the work-context proposal may be shown to a human but
  never auto-applied. This replaces Step 6.27's total dropout abstention
  with routed proposals.

## Source-reliability scoring

`source_reliability(agreements, disagreements)` returns a Beta-smoothed
posterior mean agreement rate and a 95% Wilson lower bound, so thin
evidence shrinks toward 0.5 instead of claiming perfection. Applied to
the real graph (active vs contested assertions per source), it measures
**disagreement exposure, not source error rate**: a contested assertion
may be contested because the other source is wrong, sources with no
cross-source comparison surface (ROR, Wikidata here) show zero contested
assertions by construction, and `unknown`-status assertions are excluded
from the counts and reported separately.

## Evaluation

`scripts/evaluate_reliability.py` evaluates rule-only, full hybrid, the
reliability-aware policy, and three ablations (no fallback, no
endorsement check, prior-only) over clean, ambiguous-context,
evidence-dropout, and misleading-evidence scenarios, plus a combined
ambiguous+misleading scenario where both channels are corrupted at once.
See `reports/RELIABILITY_PROFILE.md` for results and
`reports/reliability_results.json` for machine-readable output.

```bash
PYTHONPATH=src .venv/bin/python scripts/evaluate_reliability.py \
  --database data/snapshots/<snapshot>/graph/verigraph.sqlite
```

## Limits

- Priors and weights are hand-set policy constants; scores are not
  calibrated probabilities (calibration error is reported, not hidden).
- Corroboration uses only channels present in benchmark cases. Evidence
  fabricated consistently across every channel, with canonical
  identifiers, would still pass; the combined scenario shows the system
  then stops auto-applying only because the fabricated identifiers here
  are non-canonical or endorsing.
- All benchmark numbers are synthetic stress results, not real-world
  accuracy. Natural conflicts remain unlabelled.
