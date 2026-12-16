# CI, reproducibility and security hardening (Step 6.22)

## What CI runs

`.github/workflows/ci.yml` runs on pushes to `main`, pull requests and
manual dispatch, with `contents: read` permissions, no persisted checkout
credentials and **no secrets at all** — LLM paths are tested with mocks,
so CI can never spend API budget or leak a key.

1. **test job** (Python 3.12): install the exactly pinned
   `requirements-ci.txt`, `pip check`, byte-compile `src/ scripts/ tests/`,
   run `scripts/check_project.py`, then the full unit suite.
2. **docker job**: `docker compose config -q` with a dummy password
   (config validation only) and `docker build` of the API image. Nothing
   is pushed.

`.github/dependabot.yml` proposes weekly updates for GitHub Actions and
pip; a human merges after the suite passes. Action versions are pinned
by major tag (`actions/checkout@v4`, `actions/setup-python@v5`), not by
commit SHA — Dependabot keeps them current, but a compromised tag is a
residual supply-chain risk that SHA pinning would remove.

## The check gate

`PYTHONPATH=src python scripts/check_project.py` prints a JSON summary
and exits non-zero on any failure:

- **Secret scan** (`src/verigraph/security.py`) over the publishable
  tree: OpenRouter/OpenAI-style keys, GitHub tokens, AWS access keys,
  private-key headers and bearer tokens. Findings are `path:line:rule`
  only — the matched text is never printed, so CI logs stay safe.
  Excluded: `.venv/`, `.git/`, raw snapshots and RDF bulk (gitignored),
  binaries and files over 8 MiB (listed as skipped, not silently passed).
- **Benchmark artefacts** (`src/verigraph/reproducibility.py`):
  `data/benchmark/cases.jsonl` (600 cases) and
  `data/natural_conflicts/cases.jsonl` (390 cases) must match their
  manifest SHA-256 and case count, and every case line must parse.
- **JSON reports/config/schemas** must all parse.
- **Ignore rules**: `.env`, `.venv/`, snapshots and `*.sqlite` must stay
  in `.gitignore`; `.env`, `.venv` and snapshots in `.dockerignore`.

## API hardening

The read-only API now sends `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
`Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`
and `Cache-Control: no-store` on every response; interactive docs
(`/docs`, `/redoc`) are disabled while `/openapi.json` remains the
machine-readable contract; unhandled errors return a generic 500 body
that cannot leak paths, SQL or environment values. Query bounds and
read-only SQLite connections were already in place (Step 6.20).

## Honest limits

- The secret scanner is a pattern tripwire, not a proof of absence:
  novel formats, split or encoded values can evade it.
- Artefact checks prove committed benchmarks match their manifests;
  they do not re-derive them. Full reproduction needs the snapshot
  fetch scripts (raw snapshots are not committed: size and licence).
- `requirements-ci.txt` pins direct dependencies only, not the full
  transitive closure (no lockfile with hashes yet).
- CI has not run on GitHub yet: the workflow ships with this step and
  its first run happens when the queued steps (6.14 onwards) are
  pushed. Locally, the identical commands pass (see
  `reports/CI_PROFILE.md`); the Docker job in particular is unverified
  until then, since the build VM has no Docker.
- Still no auth, TLS or rate limiting on the API — it remains a
  localhost/research deployment (Step 6.21), not a public service.
