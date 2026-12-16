# Technical report + claim ledger profile (Step 6.23)

Local run, 2026-12-16, Python 3.12 venv. No LLM calls (no OpenRouter
key in the runtime environment). No new evaluation numbers — this step
makes every existing number traceable to its recorded artefact.

## What was built

- `src/verigraph/technical_report.py` — loads seven recorded artefacts
  (both benchmark manifests, evaluation / ML / downstream-QA / RDF
  result JSON, explorer snapshot), builds a 15-claim ledger and renders
  the technical report. Every number is read from an artefact at
  generation time; none is hand-typed.
- `scripts/build_technical_report.py` — writes
  `docs/TECHNICAL_REPORT.md` (221 lines: problem, architecture, data,
  repair evaluation, ML ablations, natural conflicts, downstream
  effect, interoperability/deployment, limitations, claim ledger, safe
  wording) and `reports/claim_ledger.json`. `--check` regenerates in
  memory and fails on drift.
- Claim statuses: `verified` (graph size, contested assertions,
  benchmark size, downstream behaviour, RDF/SHACL),
  `synthetic-ceiling` (hybrid, rule-only, ML structured/text/hard
  ablation), `unlabelled` (natural conflicts), `not-run` (live LLM
  baseline, live Docker/PostgreSQL, GitHub Actions run). Each claim
  carries the limitation that must be quoted with it; forbidden
  overclaim phrases ("production-ready", "state of the art",
  "real-world accuracy of 100", …) fail generation and tests.
- `README.md` rewritten: architecture diagram, results table with
  per-row status, limitations, quickstart, repository map and
  documentation index. The previous run-on status paragraph and the
  stray redacted-key line are gone; all local links resolve (tested).

## Verification

- Full suite: **81/81 tests** (71 previous + 10 new: ledger
  evidence/status/limitation completeness, values match artefacts,
  not-run/unlabelled statuses, deterministic rendering, committed
  outputs match regeneration, forbidden-phrase detection, README
  links/headings).
- `scripts/check_project.py`: ok — 140 publishable files scanned,
  0 secret findings; benchmarks 600/600 and 390/390 SHA-256 match;
  9 JSON reports parse (claim ledger included).
- `scripts/build_technical_report.py --check`: report and ledger match
  recorded evidence.

## What is verified / not verified

- Verified: report/ledger numbers equal the recorded artefacts today,
  and drift will fail `--check` and the test suite.
- Not verified / not changed: the underlying results themselves (this
  step adds no new runs), live LLM numbers, live deployment, and a
  GitHub Actions run — all still recorded as `not-run` in the ledger.
  Publication is still queued behind the pending Step 6.14 push
  approval; GitHub main remains Step 6.13.
