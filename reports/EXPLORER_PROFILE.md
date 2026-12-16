# Graph explorer / dashboard profile (Step 6.20)

Snapshot: `verigraph-phase-a-20261215T180352Z` (local SQLite graph,
git-ignored). Built 2026-12-16 with `scripts/build_explorer.py`;
payload in `docs/explorer-data.json` (582,883 bytes, ~51 KB gzipped,
SHA-256 `dc826edbd45fb6a615e7965f34485a7fd4f17192bc76d333c7d6a75917c0a95f`).
No LLM calls (no OpenRouter key in runtime environment). No new
evaluation numbers: dashboard values are copied from earlier reports.

## What the snapshot contains

- Full-graph summary: 96,696 entities, 161,595 assertions
  (active 145,554 · contested 1,764 · unknown 14,277), 801 contested
  subjects, 8 entity types, 32 predicates, 4 sources
  (OpenAlex 1,200 · Crossref 801 · ROR 2,845 · Wikidata 1,653 records).
- The 12 most-contested subjects with competing values/sources, entity
  detail and bounded neighbourhoods (`cites` excluded). The top subject
  has 6 contested assertions across title, publication_year and
  work_type (OpenAlex vs Crossref on all three); the next subjects have
  4. One shipped title contains literal `<sup>` markup, which is why the
  demo escapes all graph text before rendering.
- Five dashboard panels, all `ok`: repair benchmark (6.10), ML baseline
  (6.17), downstream QA (6.19), RDF/SHACL (6.18), natural conflicts
  (6.16, unlabelled), each with source file and limitations attached.

## Local query timings (single machine, warm cache, indicative only)

| Query | Time |
|---|---:|
| `graph_summary` (full aggregation) | ~150 ms |
| `search_entities("knowledge graph")` | ~21 ms |
| `contested_queue(limit=12)` | ~18 ms |
| `entity_detail` (top contested work) | ~2 ms |
| `neighbourhood` depth 1, excl. `cites` | ~2 ms |

Cold-cache summary was ~0.5–1.2 s. These are local SQLite timings on a
shared VM, not a serving benchmark; the static demo avoids the cost by
shipping the precomputed payload.

## Verification

- 7 new tests (`tests/test_explorer.py`): read-only connection rejects
  writes; LIKE-wildcard/injection search matches literally or not at
  all; contested values keep both sources; neighbourhood cap sets
  `truncated` and predicate exclusion works; dashboard copies values and
  marks missing reports instead of zero-filling; payload build is
  deterministic (byte-identical across two builds of the test graph,
  and the real payload hash above is reproducible from the snapshot).
- Full suite: see README status line for the count after this step.
