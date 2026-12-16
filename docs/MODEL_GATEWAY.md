# Model gateway, guardrails and DeepEval

## Gateway

OpenRouter is the model gateway. Default model chain:

1. `openai/gpt-4o-mini` — cost-efficient primary
2. `google/gemini-2.0-flash-001` — fallback
3. `meta-llama/llama-3.3-70b-instruct` — fallback

OpenRouter receives the model list for routing/fallback, provider sorting is price-first, temperature is 0, output is capped, and usage/cost/latency/attempts are recorded per case.

The key is read only from `OPENROUTER_API_KEY` at runtime. Never commit it, print it, store it in reports, or place it in scheduled-job instructions.

## Guardrails

Input guardrails:

- Expected repair labels are removed before model calls.
- Secret patterns are rejected.
- Prompt-injection phrases are rejected.
- Only case context, corrupted assertion and evidence are sent.

Output guardrails:

- JSON object required.
- Action, route and confidence are schema-checked.
- False-merge and wrong-affiliation repairs are forced to human review.
- Deterministic LangGraph validation still runs after the model proposal.
- The model cannot write canonical graph facts.

## Evaluation

- Rule-only and hybrid baselines: `scripts/evaluate_repairs.py`
- LLM-only OpenRouter baseline: `scripts/evaluate_llm.py`
- Recorded live result: 48.5% exact, 55.3% human-routed on the 103-case test split for USD 0.0200; see `reports/LLM_EVALUATION_PROFILE.md`.
- DeepEval exact-repair suite: `verigraph.deepeval_suite`

DeepEval does not replace labelled exact-repair scoring; it packages the same labelled outcome as a repeatable evaluation suite.
