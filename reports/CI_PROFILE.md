# CI / reproducibility / security profile (Step 6.22)

Local run, 2026-12-16, Python 3.12 venv. No LLM calls (no OpenRouter
key in the runtime environment). No new evaluation numbers — this step
hardens how existing results are checked, it does not change them.

## Gate results (`scripts/check_project.py`)

- Secret scan: 135 publishable files scanned, 0 findings; 3 RDF bulk
  files skipped (gitignored, listed explicitly), 0 undecodable.
- Benchmark artefacts: controlled-corruption 600/600 cases, SHA-256
  matches manifest; natural-conflicts 390/390, SHA-256 matches.
- 8 JSON reports/config/schemas parse; ignore rules intact.
- Byte-compile of `src/ scripts/ tests/`: clean. Workflow and
  Dependabot YAML: parse clean. `pip check`: no broken requirements.
- Full suite: **71/71 tests** (62 previous + 9 new: secret-scan
  detection/placeholders/clean-tree, manifest verification incl.
  tamper case, JSON/ignore checks, workflow read-only + secret-free,
  exact pins, API headers/docs-disabled).

## What is verified / not verified

- Verified locally: every command the CI `test` job will run, with the
  pinned `requirements-ci.txt` versions matching the local venv.
- Not verified: an actual GitHub Actions run (workflow ships with this
  step; first run waits on the queued 6.14+ pushes) and the CI Docker
  job (no Docker in the build VM — same gap as Step 6.21). Actions are
  pinned by major tag, not SHA; transitive dependencies are not
  hash-locked. The secret scanner is a tripwire, not a proof.
