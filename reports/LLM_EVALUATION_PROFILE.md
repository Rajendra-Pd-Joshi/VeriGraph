# Live LLM-only baseline profile

Run date: 2026-12-16. Provider: OpenRouter. Model used for every
successful call: `openai/gpt-4o-mini` (fallback chain configured,
temperature 0, price-first provider sorting). Approved budget cap:
USD 2. Key limit remaining before the run: USD 1. Total key usage after
all smokes, pilot, validation and final runs: USD 0.06641025.

The model saw work context, corrupted assertion and evidence only.
Expected repair, split and case type were withheld. Input/output
guardrails validated action, route and confidence and forced
false-merge and wrong-affiliation proposals to human review.

| Run | Split | Cases | Exact repair | Human routing | Guardrail failures | Cost USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| v1 pilot | test | 103 | 33.0% | 61.2% | 15 | 0.0155 |
| v2 validation | validation | 107 | 66.4% | 47.7% | 5 | 0.0215 |
| v2 final | test | 103 | 48.5% | 55.3% | 7 | 0.0200 |

v2 clarified action definitions in the prompt and added
validation-feedback retries (maximum 3 attempts, cost aggregated).
The v1 pilot is retained as `llm_evaluation_pilot_test_v1.json`;
validation as `llm_evaluation_validation.json`; final test as
`llm_evaluation_results.json`.

Final test accuracy by type: duplicate researcher 100.0%, unsupported
assertion 93.8%, identifier error 43.8%, venue/date conflict 37.5%,
wrong affiliation 22.7%, false merge 5.9%.

Interpretation: live LLM-only repair trails rule-only (78.6% test) and
hybrid (100% synthetic ceiling) on this controlled-corruption
benchmark. This supports the VeriGraph design choice: deterministic
constraints, provenance evidence, validation and human routing around
the model, rather than autonomous LLM repair. It is not a real-world
accuracy claim.
