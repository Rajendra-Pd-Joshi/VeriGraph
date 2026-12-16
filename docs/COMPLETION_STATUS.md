# VeriGraph completion status (Step 6.33)

## Blunt verdict

**Complete except named external gates.** The local system, benchmarks,
dashboard, technical report, claim ledger, related-work positioning and
reproducibility package are built and verified. VeriGraph is **not**
fully complete under every Step 5 acceptance criterion until the gates
below close. Do not round this up to live, adjudicated, or real-world
validated.

Claim ledger status counts: mock-tested 1, not-run 3, silver-labelled 1, synthetic-ceiling 5, synthetic-stress 2, unlabelled 2, verified 7. LLM spend: USD 0.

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
- Natural conflicts are 0/390 labelled; triage is not accuracy.
- PostgreSQL parity is fake-connection/dry-run tested, not live-verified.
- Downstream provenance-aware perfection is by construction.

## Step 5 acceptance criteria

- **partial** — Fresh checkout reproduces benchmark build from manifests. Manifests, scripts, hashes and recorded reports are in Git; raw snapshots are excluded and source APIs can change. No fresh-clone source rebuild is claimed.
- **verified-for-graph-v0** — Every active assertion has provenance. Graph v0 profile records 146,232/146,232 assertions with source and activity provenance; later graph preserves assertion lineage.
- **implemented-not-live-adjudicated** — Every accepted repair has evidence, validation and decision history. Repair workflow records evidence/validation/routing; no natural-conflict repairs have been human-accepted yet.
- **verified-in-synthetic-workflow** — Ambiguous repairs cannot bypass human review. LangGraph interrupt/resume and reliability abstention route ambiguous/misleading cases; combined corruption is fully routed.
- **partial** — Baselines and ablations share an evaluation harness. Rule, hybrid, ML, ablation, stress and reliability methods share recorded harnesses; live LLM-only baseline is not-run.
- **verified** — Headline metrics include version, split, method and uncertainty/status. Claim ledger and technical report attach evidence, status and limitation to every headline claim.
- **partial** — Public deployment works without private credentials for read-only exploration. Static GitHub Pages demo is public; Step 6.32 refresh and live Docker/PostgreSQL API remain gated on push/live verification.
- **verified** — README explains problem, architecture, data, method, results, limitations and contribution. README plus technical report, related work, reproducibility and completion-status documents.
- **verified-by-ledger-rule** — No CV/motivation metric without a recorded run. Safe wording below quotes only ledger claims with status/limitation.

## External gates / not done

- **GitHub pushes for Steps 6.30-6.33** (queued-approval): Approve/push queued step commits in order, then verify Pages.
- **GitHub Actions CI** (externally-gated): Rajendra adds .github/workflows/ci.yml manually; integration cannot publish workflow files.
- **Live LLM baseline** (not-run): Supply OpenRouter key through secure runtime env; run under USD 2, temperature 0, guardrails.
- **Natural-conflict adjudication** (unlabelled): Human adjudicators label cases; currently 0.0% labelled.
- **Entity merge review** (review-gated): Review 1,403 merge proposals and 19 contested identities before applying any merge.
- **Live Docker/PostgreSQL/pgvector** (not-run): Run Compose, migration --apply, embedding population and /similar on a Docker/PostgreSQL host.

## Safe CV / motivation wording

- Built VeriGraph, a provenance-aware scholarly knowledge-graph repair prototype integrating OpenAlex, Crossref, ROR and Wikidata into 96,696 entities and 161,595 assertions.
- Implemented assertion-level provenance, deterministic constraints, LangGraph human interrupt/resume, reliability/corroboration-aware abstention, RDF/SHACL export and a 9-panel evidence dashboard.
- On a 600-case controlled-corruption benchmark, hybrid repair reached 100% exact repair with 33.3% human routing (synthetic ceiling, not real-world accuracy); reliability-aware abstention recovered misleading-evidence exact repair from 7.8% to 66.7% with full human routing in synthetic stress tests.
- Published a 390-case natural-conflict benchmark for adjudication (currently unlabelled) and silver-labelled lexical candidate retrieval (Recall@5 94.4%, MRR 0.908 on natural variants).

## Unsafe wording — do not use

- 100% accurate knowledge-graph repair / production-ready autonomous repair.
- State-of-the-art, first, or novel truth-discovery/entity-resolution method.
- LLM baseline beaten, hallucination reduced in live models, or cost/latency optimised.
- Natural-conflict accuracy, adjudicated quality, or applied entity merges.
- Pretrained semantic embeddings or full-graph retrieval recall.
- Live Docker/PostgreSQL deployment or GitHub CI verified.
