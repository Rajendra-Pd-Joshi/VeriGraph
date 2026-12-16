# VeriGraph completion status (Step 6.33)

## Blunt verdict

**Complete except named external gates.** The local system, benchmarks,
dashboard, technical report, claim ledger, related-work positioning and
reproducibility package are built and verified. VeriGraph is **not**
fully complete under every Step 5 acceptance criterion until the gates
below close. Do not round this up to live, adjudicated, or real-world
validated.

Claim ledger status counts: live-synthetic 1, mock-tested 1, partially-adjudicated 1, silver-labelled 1, synthetic-ceiling 5, synthetic-stress 2, unlabelled 1, verified 9. LLM spend: USD 0.06641025.

## Done and verified locally

- Four-source scholarly graph with assertion provenance and contested
  values preserved rather than overwritten.
- Constraint engine, controlled-corruption benchmark, rule/hybrid/ML
  baselines, ablations and stress scenarios.
- Real LangGraph repair workflow with checkpointing and human
  interrupt/resume.
- Reliability/corroboration-aware abstention and natural-conflict triage.
- RDF/SHACL export, downstream QA behaviour evaluation, entity-resolution
  audit, lexical-hash candidate retrieval.
- SQLite/PostgreSQL API backend parity code, embedding population code,
  9-panel evidence dashboard, technical report and claim ledger.

## Synthetic / silver / unlabelled / mock-tested

- Hybrid 100% is a controlled-corruption synthetic ceiling.
- Reliability recovery is a synthetic stress result with hand-set policy.
- Lexical retrieval labels are silver labels; encoder is not pretrained.
- Natural conflicts are 124/390 labelled (AI-assisted batches); triage is not accuracy.
- PostgreSQL parity is fake-connection/dry-run tested, not live-verified.
- Downstream provenance-aware perfection is by construction.

## Step 5 acceptance criteria

- **partial** — Fresh checkout reproduces benchmark build from manifests. Manifests, scripts, hashes and recorded reports are in Git; raw snapshots are excluded and source APIs can change. No fresh-clone source rebuild is claimed.
- **verified-for-graph-v0** — Every active assertion has provenance. Graph v0 profile records 146,232/146,232 assertions with source and activity provenance; later graph preserves assertion lineage.
- **implemented-not-live-adjudicated** — Every accepted repair has evidence, validation and decision history. Repair workflow records evidence/validation/routing; no natural-conflict repairs have been human-accepted yet.
- **verified-in-synthetic-workflow** — Ambiguous repairs cannot bypass human review. LangGraph interrupt/resume and reliability abstention route ambiguous/misleading cases; combined corruption is fully routed.
- **partial** — Baselines and ablations share an evaluation harness. Rule, hybrid, ML, ablation, stress and reliability methods share recorded harnesses; live LLM-only baseline is recorded on the synthetic test split.
- **verified** — Headline metrics include version, split, method and uncertainty/status. Claim ledger and technical report attach evidence, status and limitation to every headline claim.
- **partial** — Public deployment works without private credentials for read-only exploration. Static GitHub Pages demo is public, refreshed demo verified (96,696 entities / 161,595 assertions / 9 panels), CI verified green; live Docker/PostgreSQL API verified in GitHub Actions CI #7 with a small fixture; full-graph migration remains gated.
- **verified** — README explains problem, architecture, data, method, results, limitations and contribution. README plus technical report, related work, reproducibility and completion-status documents.
- **verified-by-ledger-rule** — No CV/motivation metric without a recorded run. Safe wording below quotes only ledger claims with status/limitation.

## External gates / not done

- **Natural-conflict adjudication** (partially-adjudicated): Continue adjudication batches and add a second adjudicator for kappa; currently 124/390 labelled (31.8%), AI-assisted batches.
- **Entity merge review** (review-gated): 100-proposal stratified sample audited; 54 flagged rows human-verified with 54/54 agreement. Remaining proposals and sampled-out rows are unverified; explicit batch approval is still required before applying any merge.
- **Full-graph PostgreSQL migration** (gated): Live Compose/PostgreSQL/pgvector verified in CI #7 with a fixture; migration --apply and embedding population for the full graph still need the local graph database.

## Safe CV / motivation wording

- Built VeriGraph, a provenance-aware scholarly knowledge-graph repair prototype integrating OpenAlex, Crossref, ROR and Wikidata into 96,696 entities and 161,595 assertions.
- Implemented assertion-level provenance, deterministic constraints, LangGraph human interrupt/resume, reliability/corroboration-aware abstention, RDF/SHACL export and a 9-panel evidence dashboard.
- On a 600-case controlled-corruption benchmark, hybrid repair reached 100% exact repair with 33.3% human routing (synthetic ceiling, not real-world accuracy); reliability-aware abstention recovered misleading-evidence exact repair from 7.8% to 66.7% with full human routing in synthetic stress tests.
- Published a 390-case natural-conflict benchmark for adjudication (124/390 labelled in AI-assisted batches) and silver-labelled lexical candidate retrieval (Recall@5 94.4%, MRR 0.908 on natural variants).

## Unsafe wording — do not use

- 100% accurate knowledge-graph repair / production-ready autonomous repair.
- State-of-the-art, first, or novel truth-discovery/entity-resolution method.
- Hallucination reduced in live models, or cost/latency optimised beyond the recorded run.
- Natural-conflict accuracy, adjudicated quality, or applied entity merges.
- Pretrained semantic embeddings or full-graph retrieval recall.
- Full-graph Docker/PostgreSQL migration verified (only CI fixture scope is verified).
