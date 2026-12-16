# Downstream QA and source attribution (Step 6.19)

## Why

Repair accuracy measures the repair layer. It does not measure what a
*consumer* of the graph does with contested and unknown assertions — the
exact failure VeriGraph exists to prevent is a downstream answer that
presents a contested value, or an unresolved candidate institution, as
settled fact with a confident citation. This step evaluates that layer.

## Design

`src/verigraph/downstream_qa.py` builds deterministic questions from the
assertion store (hash-sampled, seed `verigraph-downstream-qa-v1`, contested
subjects oversampled) across nine types: authors, publication year, title,
venue, DOI and work type of a work; affiliation of a researcher; country of
an institution; and the institution behind an affiliation string.

Gold behaviour comes from assertion status: answer from `active` values,
flag `contested` value sets instead of picking one, abstain when only
`unknown` evidence exists. Three deterministic consumers are compared:

- **provenance_aware** — status-respecting, cites every source record
  supporting each claimed value.
- **naive_first** — status-blind: first assertion(s) found, one citation
  per value. This models a consumer reading direct triples / raw rows
  without the status model.
- **no_citation** — provenance-aware values with citations stripped,
  isolating the attribution gap from the answering gap.

Metrics: behaviour accuracy, exact accuracy, value F1, unsupported-claim
rate (settled claims with no `active` support), citation coverage,
citation precision (cited assertion really asserts the claimed value;
undefined — not zero — when a strategy correctly abstains), and
source-set recall (fraction of sources asserting a gold value that were
cited for it).

A **leave-one-source-out** check adds a signal not defined by status:
predict a work's title/year from OpenAlex alone and score against
Crossref, and vice versa, over works both sources assert.

## Run

```bash
PYTHONPATH=src .venv/bin/python scripts/evaluate_downstream_qa.py \
  --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
  --out reports/downstream_qa_results.json
```

## Limitations (read before quoting any number)

- Gold derives from the store's own statuses, so provenance-aware exact
  accuracy is behaviour *conformance* by construction, not factual
  accuracy. The informative results are the naive consumer's failure
  modes and the leave-one-source-out disagreement rates.
- Contested subjects are oversampled (281 of 2,081 questions flag
  contested; 200 abstain), so headline rates are not population rates
  over the graph. Per-type results are in the JSON report.
- Leave-one-source-out agreement is cross-source consistency; OpenAlex
  and Crossref can share an upstream error, so agreement is not truth.
- No LLM answering is evaluated: no OpenRouter key was present in the
  runtime environment for this run. The gateway/DeepEval harness
  (Step 6.15) is where LLM QA with citations belongs once a key is
  available; these deterministic strategies are its baselines.
