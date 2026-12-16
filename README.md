# VeriGraph

Provenance-aware heterogeneous data integration and knowledge-graph repair
with constraint validation and human oversight.

VeriGraph integrates fragmented scholarly records from **OpenAlex,
Crossref, ROR and Wikidata** into a versioned assertion graph, detects
inconsistent assertions with explicit constraints, proposes
evidence-backed repairs, validates them deterministically, routes
ambiguous cases to a human instead of guessing, and measures each part
against recorded benchmarks. Contested values stay visible with their
sources; nothing is silently overwritten.

**Live demo:** https://rajendra-pd-joshi.github.io/VeriGraph/ ·
**Technical report:** [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md) ·
**Claim ledger:** [reports/claim_ledger.json](reports/claim_ledger.json)

## Architecture

```text
OpenAlex ─┐
Crossref ─┤  snapshot fetchers (manifest + SHA-256 per artefact)
ROR ──────┤
Wikidata ─┘
          ▼
Assertion store (SQLite/PostgreSQL backends; pgvector + lexical encoder)
  entities · assertions with status/confidence/provenance ·
  constraints · violations · repair proposals · human review queue
          ├─► Constraint engine (identity, type, temporal, provenance)
          ├─► LangGraph repair workflow: get_context → get_evidence →
          │   submit_proposal → validate_proposal → auto-accept
          │   candidate | human-review interrupt (checkpointed)
          ├─► OpenRouter gateway + guardrails + DeepEval suite
          │   (live LLM-only baseline recorded; see claim ledger)
          ├─► RDF export + SHACL validation (reified assertions)
          ├─► Entity-resolution audit (identifier validation,
          │   duplicate components, merge proposals — never auto-merge)
          ├─► Lexical-hash embeddings (384d, local, non-pretrained)
          │   candidate retrieval for review — never auto-merge
          └─► Read-only explorer API + static dashboard demo
```

Invariants: the repair agent never writes directly to the canonical
graph; every active assertion requires provenance; ambiguous or
high-risk repairs require human review.

## Results

All numbers are generated from recorded artefacts; each carries a status
and limitation in the [claim ledger](reports/claim_ledger.json).

| Result | Value | Status |
|---|---:|---|
| Integrated graph | 96,696 entities, 161,595 assertions (1,764 contested, 801 contested subjects) | verified |
| Hybrid repair, 600-case controlled-corruption benchmark | 100.0% exact, 33.3% routed to humans | synthetic ceiling |
| Rule-only repair, same benchmark | 83.3% exact | synthetic ceiling |
| ML baseline, structured features / text only (test) | 100.0% / 56.3% exact | synthetic ceiling |
| Live LLM-only baseline, gpt-4o-mini (test) | 48.5% exact, 55.3% human-routed, USD 0.0200 | live model, synthetic benchmark |
| Stress ablations | ambiguous context 100.0% hybrid vs 0.0% rule-only; misleading evidence 7.8% hybrid vs 66.7% rule-only | synthetic stress test |
| Reliability-aware repair (Step 6.28) | misleading evidence 66.7% exact, 100% human-routed, 0 auto-applied (hybrid: 7.8%, 84.3% auto harmful); clean 100.0% at unchanged 33.3% routing | synthetic stress test |
| Natural-conflict benchmark | 390 cases from a 2,098-case pool; 124/390 labelled in AI-assisted batch 1 | partially adjudicated |
| Reliability triage (Step 6.29) | 390 cases banded for adjudication: 165 balanced, 113 benign-variant candidates, 56 needs external evidence, 55 insufficient corroboration, 1 suggested leader; contested QA values ranked, never settled | unlabelled, no accuracy claimed |
| Status-blind downstream consumer | 40.1% unsupported-claim rate over 2,081 questions | verified behaviour |
| RDF export | 1,521,787 triples, 0 SHACL violations | verified |
| Lexical candidate retrieval (Step 6.30) | natural variants test Recall@5 94.4%, MRR 0.908; 32,128 named entities encodable | silver labels, lexical not semantic |
| Entity-resolution audit | 1,544 duplicate components: 1,403 merge proposals, 122 variant-name groups, 19 contested identities | verified inventory; 54/54 flagged sample rows human-verified, no merges applied |

The 100% figures are a **clean synthetic-benchmark ceiling, not
real-world accuracy**: injected corruptions are far more regular than
natural cross-source conflict, and the ML ablation shows the benchmark
is metadata-separable. The natural-conflict benchmark is published for
human adjudication and no accuracy is claimed on it yet.

## Limitations

- Live LLM-only baseline is recorded (48.5% test exact); no live
  LLM-hybrid comparison or DeepEval live run yet.
- Docker Compose + PostgreSQL/pgvector package is verified by tests and
  a deterministic migration dry-run (266,965 rows); a live
  `docker compose up`, migration `--apply`, embedding population and
  pgvector `/similar` are still live-unverified; Step 6.31 implements
  backend parity and population code, but the build VM had no Docker,
  `psql`, or PostgreSQL DSN.
- CI workflow was added manually (commit 8e73641); the first GitHub
  Actions run result still needs independent verification.
- Provenance presence is not provenance truth: misleading-evidence stress
  drops hybrid exact repair to 7.8%. Step 6.28 corroboration recovers
  66.7% exact with everything human-routed and nothing auto-applied, but
  priors/weights are hand-set policy constants, evidence fabricated
  consistently across all channels with canonical identifiers would still
  pass, and combined context+evidence corruption collapses exact repair
  to 0% (safely routed, not repaired).
- One bounded scholarly cohort; downstream gold derives from assertion
  statuses with contested subjects oversampled.

## Quickstart

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-ci.txt
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
PYTHONPATH=src .venv/bin/python scripts/check_project.py
PYTHONPATH=src .venv/bin/python scripts/build_technical_report.py --check
```

Optional live paths need credentials supplied through the environment
(never committed): `OPENALEX_API_KEY` for snapshot fetching and
`OPENROUTER_API_KEY` for the model gateway. See
[docs/MODEL_GATEWAY.md](docs/MODEL_GATEWAY.md) and
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Repository map

- `src/verigraph/` — connectors, assertion store, constraints, repair
  agent (LangGraph), gateway/guardrails, benchmarks, explorer API,
  RDF export, PostgreSQL migration, report/claim-ledger generation.
- `scripts/` — snapshot fetchers, benchmark builders, evaluators,
  `check_project.py` gate, `build_technical_report.py`.
- `data/benchmark/`, `data/natural_conflicts/` — committed benchmark
  cases with SHA-256 manifests. Raw source snapshots stay out of Git.
- `docs/` — design notes per subsystem plus the generated
  [technical report](docs/TECHNICAL_REPORT.md) and static demo.
- `reports/` — per-step profiles, machine-readable results and the
  claim ledger.
- `deploy/`, `docker-compose.yml`, `Dockerfile` — PostgreSQL/pgvector
  deployment package.

## Documentation

- [Technical report](docs/TECHNICAL_REPORT.md) — architecture, results,
  limitations, claim ledger, safe wording.
- [Phase A scope](docs/PHASE_A_SCOPE.md) ·
  [Assertion store](docs/ASSERTION_STORE.md) ·
  [Constraints](docs/CONSTRAINTS.md) ·
  [Benchmark](docs/BENCHMARK.md) ·
  [Natural conflicts](docs/NATURAL_CONFLICTS.md) ·
  [Adjudication guide](docs/ADJUDICATION_GUIDE.md) ·
  [Adjudication workflow](docs/ADJUDICATION_WORKFLOW.md)
- [ML baseline](docs/ML_BASELINE.md) ·
  [Ablations and stress evaluation](docs/ABLATIONS.md) ·
  [Source reliability and corroboration](docs/RELIABILITY.md) ·
  [Reliability triage](docs/RELIABILITY_TRIAGE.md) ·
  [Downstream QA](docs/DOWNSTREAM_QA.md) ·
  [RDF/SHACL](docs/RDF_SHACL.md) ·
  [Explorer](docs/EXPLORER.md) ·
  [Model gateway](docs/MODEL_GATEWAY.md)
- [Entity resolution](docs/ENTITY_RESOLUTION.md) ·
  [Lexical embeddings](docs/EMBEDDINGS.md) ·
  [Deployment](docs/DEPLOYMENT.md) ·
  [CI/reproducibility](docs/CI_REPRODUCIBILITY.md) ·
  [Data licences](docs/DATA_LICENCES.md) ·
  [Security](SECURITY.md)

## Status

Steps 6.1–6.33 built locally; complete except named external gates step by step: cohort snapshots, assertion store,
constraints, controlled-corruption benchmark, rule/hybrid repair,
LangGraph workflow with human interrupt/resume, public demo, Wikidata
expansion, OpenRouter gateway, natural-conflict benchmark, ML baseline
and ablations, RDF/SHACL, downstream QA, graph explorer/dashboard,
PostgreSQL/Docker package, CI/security hardening, evidence-generated
technical report with claim ledger, an entity-resolution audit
(identifier validation, duplicate components, non-destructive merge
proposals), a blind adjudication workflow (stratified
double-labelling, strict label import, per-category kappa; sheets blank,
124/390 labelled after AI-assisted batch 1), and constraint C9 identifier canonicalisation (36
violations on a graph copy: 31 Unicode-dash DOIs, 2 malformed, 3
collision groups; canonical store untouched), and component
ablations with statistical analysis and stress scenarios (ambiguous
context, evidence dropout, misleading evidence), and source-reliability
scoring with cross-channel corroboration and conflict-aware abstention,
and reliability triage of the natural conflicts plus
support-ranked downstream QA (contested values ranked, never settled;
no natural-conflict accuracy claimed), and deterministic 384-dimension
lexical-hash embeddings with leave-one-entity-out candidate-retrieval
evaluation (silver labels; not a pretrained semantic model), and
SQLite/PostgreSQL API backend parity with idempotent embedding
population (live Docker/PostgreSQL verified in CI with a fixture; full-graph migration gated), and a 9-panel
evidence dashboard/report refresh carrying limitations with every number,
related-work positioning, reproducibility checklist and final evidence
audit. See [completion status](docs/COMPLETION_STATUS.md),
[related work](docs/RELATED_WORK.md) and
[reproducibility](docs/REPRODUCIBILITY.md).
