# Controlled-corruption benchmark

The Phase A benchmark contains 600 labelled cases, 100 each for:

- duplicate researcher
- false merge
- wrong affiliation
- identifier error
- venue/date conflict
- unsupported assertion

Cases are generated deterministically from graph version 0 with seed `verigraph-corruption-v1`. Each case contains work context, the corrupted assertion, evidence and the expected repair action/target.

Splits are assigned by deterministic hash of the selected work ID: 60% train, 20% validation and 20% test. This keeps cases from the same work in one split.

The benchmark measures repair correctness against known ground truth. Natural cross-source conflicts remain separate and are not treated as labelled errors.
