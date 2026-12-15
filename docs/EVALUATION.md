# Repair evaluation

Methods in the first run:

- **Rule-only** sees work context and the corrupted assertion.
- **Hybrid** also sees provenance evidence, validates that evidence exists, and routes false-merge and wrong-affiliation repairs to human review.
- Neither method receives the expected repair.

Metrics:

- Exact repair accuracy
- Action accuracy
- Human-routing rate
- Unsupported-assertion error rate
- False-merge error rate
- Accuracy by split and case type

Controlled corruption is easier than natural conflict. Results must be reported with benchmark version, split and method, and must not be presented as real-world repair accuracy.
