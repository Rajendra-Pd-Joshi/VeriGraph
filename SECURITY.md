# Security policy

VeriGraph is a research prototype. The public surface is a static
read-only demo; the API package binds to localhost and has no auth, TLS
or rate limiting, so do not expose it to the public internet as-is.

## Secrets

- API keys are read only from environment variables
  (`OPENROUTER_API_KEY`, `OPENALEX_API_KEY`, `VERIGRAPH_LLM_API_KEY`)
  and the database password/DSN from `POSTGRES_PASSWORD` /
  `VERIGRAPH_DATABASE_URL`. No credential has a committed default.
- `.env` is gitignored and dockerignored; `.env.example` contains
  placeholders only.
- CI (`scripts/check_project.py`) scans the publishable tree for
  credential shapes and fails the build on a match, reporting only
  `path:line:rule` — never the matched value.
- If a real key is ever committed, rotate it first; removing it from
  history afterwards does not un-leak it.

## Reporting

Open a GitHub issue for non-sensitive problems. For anything involving
a leaked credential, contact the repository owner privately instead of
posting the value anywhere.
