# Graph explorer, query layer and evaluation dashboard (Step 6.20)

## Why

Steps 6.14–6.19 added sources, benchmarks and evaluations, but the only
human-facing view was the Phase A demo: stale headline counts, one repair
case picker and a violation table. A reviewer could not inspect a
contested subject, see its competing values with sources, walk its
neighbourhood, or read the evaluation results next to their limitations.
This step builds that layer without weakening the project's guardrails.

## Design

`src/verigraph/explorer.py` is a read-only query layer over the SQLite
assertion store:

- **Read-only by construction.** Connections use SQLite `mode=ro`; a
  test asserts writes raise. There is no raw-SQL endpoint anywhere.
- **Parameterised search.** Substring search over canonical name / entity
  id with LIKE wildcards (`%`, `_`, `\`) escaped and the text bound as a
  parameter; entity-type filter and capped limits. Injection strings
  match nothing (tested).
- **Status is never hidden.** Every assertion carries
  `active`/`contested`/`unknown` plus its source, contested assertions
  sort first, and entity detail groups values by predicate with status
  and source counts. Competing values are listed, never merged — the
  exact consumer failure measured in Step 6.19.
- **Bounded neighbourhoods.** Breadth-first expansion (depth ≤ 2, node
  cap) over object-valued assertions, deterministic ordering, and an
  explicit `truncated` flag. `cites` (~80k assertions) can be excluded;
  the exclusion is recorded in the result.
- **Contested queue.** Subjects ranked by contested-assertion count,
  each with its competing predicate/value/source rows.

`evaluation_dashboard()` re-shapes the JSON reports from Steps 6.10,
6.16, 6.17, 6.18 and 6.19 into panels. Values are copied verbatim, each
panel names its source file and carries its limitations, and a missing
report renders as `missing` with no numbers — never zero-filled.

## Surfaces

- **API** (`src/verigraph/api.py`, all read-only): `/summary`, `/search`,
  `/entity`, `/neighbourhood`, `/contested`, `/dashboard`, alongside the
  existing `/violations`, `/repairs`, `/reviews`. Limits/depth are
  validated (`422` outside bounds), unknown entities return `404`.
- **Static demo** (`docs/index.html` + `docs/explorer-data.json`): the
  GitHub Pages site cannot query the 77 MB SQLite graph, so
  `scripts/build_explorer.py` ships a deterministic bounded snapshot —
  full-graph counts, the 12 most-contested subjects with competing
  values and neighbourhoods, and the dashboard panels. Snapshot search
  covers only the shipped examples and says so on the page; full search
  is the API's job. All graph text is HTML-escaped before rendering
  (real titles contain markup such as `<sup>`).

## Run

```bash
PYTHONPATH=src .venv/bin/python scripts/build_explorer.py \
  --db data/snapshots/<snapshot>/graph/verigraph.sqlite \
  --out docs/explorer-data.json
VERIGRAPH_DATABASE=data/snapshots/<snapshot>/graph/verigraph.sqlite \
  PYTHONPATH=src .venv/bin/uvicorn verigraph.api:app --port 8000
```

## Limitations

- The static snapshot is a snapshot: counts and examples age until the
  build script is re-run; it is not a live view of the graph.
- Snapshot search does not search all 96,696 entities — only the shipped
  contested examples and their neighbourhoods.
- Neighbourhoods exclude `cites` in the demo/API default and cap nodes;
  `truncated=true` means partial, and literal assertions appear on the
  entity view, not as graph edges.
- Dashboard numbers inherit every limitation of their source reports
  (synthetic-benchmark ceiling, unlabelled natural conflicts,
  status-derived QA gold). The dashboard adds no new measurement.
- Search is substring matching, not ranked retrieval or embeddings;
  `/summary` is the slowest endpoint (~150 ms warm locally) because it
  aggregates the full assertion table.
