# Demo / dashboard / report refresh profile (Step 6.32)

## Refreshed

- Static dashboard now has 9 evidence panels:
  repair benchmark, ML baseline, downstream QA, RDF/SHACL,
  natural conflicts, reliability, reliability triage,
  lexical embeddings, deployment parity.
- Every panel copies values from its named report JSON and carries the
  report limitations into the browser; no metric is recomputed in JS.
- Explorer payload regenerated from the current graph:
  96,696 entities, 161,595 assertions, 801 contested subjects,
  12 contested examples.
- Demo headline stats refreshed: 1,200 selected works, 96,696 entities,
  161,595 assertions, 1,398 recorded constraint violations,
  600 benchmark cases, 200 human-review cases.
- Technical report and claim ledger regenerated with Step 6.27–6.31
  claims and expanded statuses: verified, synthetic-ceiling,
  synthetic-stress, silver-labelled, unlabelled, mock-tested, not-run,
  externally-gated.

## Verification

- Dashboard JSON parses; all 9 panels report `status: ok`.
- Extracted demo JavaScript passes `node --check`.
- Technical-report regeneration check passes.
- GitHub Pages cannot show this refresh until queued Step 6.30–6.32
  commits are approved/pushed and Pages rebuilds; local verification is
  not live-demo verification.

## Limitations

- Synthetic, silver-labelled, unlabelled, mock-tested and not-run claims
  remain visibly labelled and must not be quoted as real-world results.
- Natural conflicts remain 0/390 labelled.
- Live LLM, live Docker/PostgreSQL and GitHub CI remain gated.
