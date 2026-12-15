# Controlled-corruption benchmark profile

- Version: 0.1.0
- Seed: `verigraph-corruption-v1`
- Cases: 600
- Cases SHA-256: `fbedd32a25c801150700f9cc30244b358c2248f1f990a307aac1ad26366e7bb4`

Case types, 100 each:

- Duplicate researcher
- False merge
- Wrong affiliation
- Identifier error
- Venue/date conflict
- Unsupported assertion

Splits by deterministic selected-work hash:

- Train: 390
- Validation: 107
- Test: 103

Each case includes work context, corrupted assertion, evidence and expected repair action/target. Natural conflicts are excluded from labelled ground truth.
