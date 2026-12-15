# Repair evaluation profile

Benchmark: controlled-corruption v0.1.0, 600 cases.

| Method | Exact repair | Test split | Human routing |
|---|---:|---:|---:|
| Rule-only | 83.3% | 78.6% | 16.7% |
| Hybrid | 100.0% | 100.0% | 33.3% |

Rule-only repairs every case type except wrong affiliation, where work context alone does not identify the correct institution. Hybrid uses provenance evidence for affiliation repair and routes false-merge and wrong-affiliation cases to human review.

Important limitation: the hybrid score is a controlled-benchmark ceiling, not real-world accuracy. Evidence in these synthetic cases is cleaner than natural cross-source conflict, and the LLM-only baseline has not yet been run. The result validates the harness and evidence pathway; it should not be quoted in application material without that context.
