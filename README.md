# VeriGraph

Provenance-aware heterogeneous data integration and knowledge-graph repair with constraint validation and human oversight.

VeriGraph integrates fragmented scholarly records into a versioned knowledge graph, detects inconsistent assertions, proposes evidence-backed repairs with an LLM agent, validates those repairs deterministically, routes ambiguous cases to a human, and measures whether the hybrid system is more correct than rule-only or LLM-only alternatives.

## Locked delivery phases

### Phase A — application evidence

- Sources: OpenAlex, Crossref and ROR
- Bounded scholarly cohort with reproducible snapshot manifests
- Assertion-level PostgreSQL store with provenance
- Focused identity, type, temporal and provenance constraints
- Controlled-corruption benchmark
- Rule-only, LLM-only and hybrid baselines
- LangGraph repair agent with typed tools and human review
- Minimal deployed read-only demo and one honest results table

### Phase B — post-submission depth

- Wikidata, natural conflicts, embedding/ML baseline and full ablations
- SHACL/RDF validation and downstream QA
- Graph explorer, query view, evaluation dashboard and technical report

Phase B is proposed direction until built and evaluated. No result is claimed without a recorded run.

## Guardrails

- The repair agent never writes directly to the canonical graph.
- Ambiguous or high-risk repairs require human review.
- Every active assertion requires provenance.
- Crossref abstracts are excluded from redistributed benchmark data by default.
- ORCID is optional validation only; the benchmark does not depend on ORCID-only data.

## Current status

Step 6.10: evaluation harness run on benchmark v0.1.0: rule-only exact repair 83.3%, hybrid 100% under clean synthetic evidence, with 33.3% human routing. This is a harness ceiling, not real-world accuracy. LangGraph repair agent and review interface are next.

## Local checks

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/fetch_openalex_snapshot.py --dry-run
OPENALEX_API_KEY=... PYTHONPATH=src python3 scripts/fetch_openalex_snapshot.py
```
