# VeriGraph Phase A scope

Locked 15 December 2026.

## Included

1. OpenAlex, Crossref and ROR ingestion.
2. One bounded data-engineering / knowledge-graph / AI research cohort.
3. Snapshot manifests with source versions, queries and checksums.
4. Assertion-level PostgreSQL store with provenance.
5. Six to eight identity, type, temporal and provenance constraints.
6. Controlled corruptions:
   - duplicate researcher
   - false merge
   - wrong affiliation
   - missing identifier
   - malformed identifier
   - venue/date conflict
   - unsupported assertion
7. Rule-only, LLM-only and full-hybrid baselines in one evaluation harness.
8. LangGraph repair agent with typed tools, structured proposals, deterministic validation and human-review queue.
9. Minimal deployed read-only demo.
10. Results table with dataset version, split, repair precision/recall, unsupported-repair rate and false-merge rate.

## Excluded until Phase B

- Wikidata ingestion
- Natural-conflict adjudication track
- Embedding/ML baseline and full ablations
- SHACL/RDF validation
- Downstream QA
- Graph explorer, query view and evaluation dashboard
- Full technical report

## Non-negotiable rules

- No direct agent writes to the canonical graph.
- No auto-acceptance of ambiguous or high-risk repairs.
- No active assertion without provenance.
- No invented or unrecorded metrics.
- No benchmark dependency on ORCID-only data.
- No redistribution of Crossref abstracts by default.
