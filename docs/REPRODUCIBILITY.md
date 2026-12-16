# Reproducibility and release checklist (Step 6.33)

## Reproduce locally

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -q
PYTHONPATH=src .venv/bin/python scripts/check_project.py
PYTHONPATH=src .venv/bin/python scripts/build_technical_report.py --check
PYTHONPATH=src .venv/bin/python scripts/final_audit.py --check
```

Recorded evidence lives in `reports/*.json` and `reports/*PROFILE.md`.
The public demo payload is regenerated with `scripts/build_explorer.py`
and `scripts/refresh_demo.py`; dashboard values are copied from report
artefacts, not recomputed in the browser.

## Data and licences

- OpenAlex: CC0. ROR: CC0. Wikidata: CC0.
- Crossref bibliographic metadata is reused without redistributing
  abstracts by default.
- ORCID Public API is non-commercial and is not a benchmark dependency.
- Raw snapshots and local graph databases are excluded from Git; source
  manifests, queries, timestamps and checksums are recorded instead.
- Source APIs can change. A fresh source pull is a new snapshot, not a
  bit-identical reproduction of the recorded graph.

## Benchmark integrity

- Controlled corruption: 600 cases, SHA-256 verified by project gate.
- Natural conflicts: 390 published cases from a 2,098-case pool,
  SHA-256 verified by project gate, 124/390 labelled after AI-assisted batch 1.
- Synthetic and silver-labelled metrics must keep their status and
  limitation whenever quoted.

## Release checklist

- [x] Full unit suite passes locally.
- [x] Project gate: benchmark hashes, JSON reports, ignore rules and
      secret scan pass locally.
- [x] Technical report and claim ledger regenerate deterministically.
- [x] Demo JSON parses and JavaScript syntax checks locally.
- [x] README, related work, deployment, embeddings and completion
      status document limitations and gates.
- [x] Step 6.30–6.33 commits approved and pushed in order.
- [x] GitHub Pages rebuild verified after push (deployment #25; 96,696 entities / 161,595 assertions / 9 panels).
- [x] `.github/workflows/ci.yml` added manually (commit 8e73641).
- [x] GitHub Actions CI independently verified green (CI #1 8e73641 and CI #2 b18555d).
- [x] Live Docker/PostgreSQL/pgvector verified in GitHub Actions
      CI #7 (3669940) with a small fixture: Compose up, /health,
      extensions, HNSW index, /search and /similar.
- [ ] Full-graph PostgreSQL migration --apply and embedding
      population verified (needs local graph database).
- [x] Live LLM baseline run under a securely supplied key and USD 2 budget cap (total key usage USD 0.0664).
- [ ] Natural conflicts adjudicated by humans; agreement reported.
- [x] Entity merge sample reviewed (54 flagged rows human-verified, 54/54 agreement); no merge applied without explicit batch approval.

Unchecked items are external gates, not hidden TODOs. VeriGraph should
be described as complete except those named gates until they close.
