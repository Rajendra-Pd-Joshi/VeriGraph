"""Read-only graph explorer, query layer and evaluation dashboard (Step 6.20).

Design rules, in order of importance:

1. **Read-only.** Every connection is opened with SQLite ``mode=ro``; the
   explorer can never mutate the canonical graph, matching the repair
   agent's no-direct-write guardrail.
2. **No raw SQL from callers.** Search text is a bound parameter with LIKE
   wildcards escaped; filters are allow-listed values, limits are capped.
3. **Status is never hidden.** Every assertion returned carries its
   ``active`` / ``contested`` / ``unknown`` status and its source, so a
   consumer of this layer cannot silently present a contested value or an
   unresolved candidate as settled fact (the failure measured in 6.19).
4. **Bounded.** Neighbourhood expansion caps nodes/edges and reports
   ``truncated`` instead of pretending the view is complete -- ``cites``
   alone has ~80k assertions in the current graph.
5. **Dashboard numbers are copied, not recomputed or invented.**
   :func:`evaluation_dashboard` only re-shapes the JSON reports written by
   earlier steps and preserves their ``limitations`` verbatim. A missing
   report yields a ``missing`` panel, never a fabricated zero.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

MAX_LIMIT = 200
MAX_NODES = 200
STATUSES = ("active", "contested", "unknown")
# Contested first: a truncated view must drop settled facts before it
# drops the conflicts a reviewer actually came to see.
_STATUS_ORDER = {"contested": 0, "unknown": 1, "active": 2}


def connect_readonly(path: Path) -> sqlite3.Connection:
    if not Path(path).exists():
        raise FileNotFoundError(f"Graph database not found: {path}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _cap(limit: int, maximum: int = MAX_LIMIT) -> int:
    return max(1, min(int(limit), maximum))


def _entity(row: Any) -> dict[str, Any]:
    identifiers = row["identifiers_json"]
    if isinstance(identifiers, str):
        identifiers = json.loads(identifiers or "{}")
    return {
        "entity_id": row["entity_id"],
        "entity_type": row["entity_type"],
        "canonical_name": row["canonical_name"],
        "identifiers": identifiers or {},
    }


def _entity_columns(connection: Any) -> str:
    identifiers = (
        "identifiers AS identifiers_json"
        if getattr(connection, "dialect", "sqlite") == "postgres"
        else "identifiers_json"
    )
    return f"entity_id, entity_type, canonical_name, {identifiers}"


def graph_summary(connection: Any) -> dict[str, Any]:
    def counts(sql: str) -> dict[str, int]:
        return {row[0]: row[1] for row in connection.execute(sql)}

    # One grouped scan of assertions feeds predicates, statuses and total.
    predicates: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    for predicate, status, n in connection.execute(
        "SELECT predicate, status, COUNT(*) FROM assertions GROUP BY 1, 2"
    ):
        predicates[predicate] += n
        statuses[status] += n
    entity_types = counts(
        "SELECT entity_type, COUNT(*) FROM entities GROUP BY 1 ORDER BY 2 DESC"
    )
    return {
        "entities": sum(entity_types.values()),
        "assertions": sum(statuses.values()),
        "entity_types": entity_types,
        "predicates": dict(predicates.most_common()),
        "statuses": dict(statuses.most_common()),
        "sources": counts(
            "SELECT source, COUNT(*) FROM source_records GROUP BY 1 ORDER BY 2 DESC"
        ),
        "contested_subjects": connection.execute(
            "SELECT COUNT(DISTINCT subject_id) FROM assertions "
            "WHERE status = 'contested'"
        ).fetchone()[0],
    }


def search_entities(
    connection: Any,
    query: str,
    *,
    entity_type: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Substring search over canonical name and entity id (parameterised)."""
    text = (query or "").strip()
    if not text:
        return []
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    like = "ILIKE" if getattr(connection, "dialect", "sqlite") == "postgres" else "LIKE"
    sql = (
        f"SELECT {_entity_columns(connection)} FROM entities "
        f"WHERE (canonical_name {like} ? ESCAPE '\\' "
        f"OR entity_id {like} ? ESCAPE '\\')"
    )
    params: list[Any] = [pattern, pattern]
    if entity_type:
        sql += " AND entity_type = ?"
        params.append(entity_type)
    # Exact-name matches first, then shortest name (closest match), then id
    # for determinism.
    sql += (
        " ORDER BY (lower(canonical_name) = lower(?)) DESC, "
        "length(coalesce(canonical_name, entity_id)), entity_id LIMIT ?"
    )
    params += [text, _cap(limit)]
    return [_entity(row) for row in connection.execute(sql, params)]


def _assertions(
    connection: Any, where: str, params: list[Any], limit: int
) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT a.assertion_id, a.subject_id, a.predicate, a.object_id, "
        "a.literal_value, a.status, a.confidence, a.source_record_id, "
        "s.source, o.canonical_name AS object_name, o.entity_type AS object_type, "
        "sub.canonical_name AS subject_name, sub.entity_type AS subject_type "
        "FROM assertions a "
        "JOIN source_records s ON s.source_record_id = a.source_record_id "
        "LEFT JOIN entities o ON o.entity_id = a.object_id "
        "LEFT JOIN entities sub ON sub.entity_id = a.subject_id "
        f"WHERE {where}",
        params,
    ).fetchall()
    items = [dict(row) for row in rows]
    items.sort(
        key=lambda a: (
            _STATUS_ORDER.get(a["status"], 3),
            a["predicate"],
            a["object_id"] or a["literal_value"] or "",
            a["source"],
        )
    )
    return items[:limit]


def entity_detail(
    connection: Any, entity_id: str, *, limit: int = MAX_LIMIT
) -> dict[str, Any] | None:
    row = connection.execute(
        f"SELECT {_entity_columns(connection)} FROM entities WHERE entity_id = ?",
        (entity_id,),
    ).fetchone()
    if row is None:
        return None
    cap = _cap(limit)
    outgoing = _assertions(connection, "a.subject_id = ?", [entity_id], cap)
    incoming = _assertions(connection, "a.object_id = ?", [entity_id], cap)
    total_out = connection.execute(
        "SELECT COUNT(*) FROM assertions WHERE subject_id = ?", (entity_id,)
    ).fetchone()[0]
    total_in = connection.execute(
        "SELECT COUNT(*) FROM assertions WHERE object_id = ?", (entity_id,)
    ).fetchone()[0]
    by_predicate: dict[str, dict[str, Any]] = {}
    for assertion in outgoing:
        group = by_predicate.setdefault(
            assertion["predicate"],
            {"predicate": assertion["predicate"], "values": [], "statuses": Counter(),
             "sources": Counter()},
        )
        value = assertion["object_id"] or assertion["literal_value"]
        if value not in group["values"]:
            group["values"].append(value)
        group["statuses"][assertion["status"]] += 1
        group["sources"][assertion["source"]] += 1
    groups = [
        {**g, "statuses": dict(g["statuses"]), "sources": dict(g["sources"]),
         "contested": g["statuses"].get("contested", 0) > 0}
        for g in sorted(by_predicate.values(), key=lambda g: g["predicate"])
    ]
    return {
        "entity": _entity(row),
        "outgoing": outgoing,
        "incoming": incoming,
        "outgoing_total": total_out,
        "incoming_total": total_in,
        "truncated": total_out > len(outgoing) or total_in > len(incoming),
        "predicates": groups,
        "has_contested": any(g["contested"] for g in groups),
    }


def neighbourhood(
    connection: Any,
    entity_id: str,
    *,
    depth: int = 1,
    max_nodes: int = 60,
    exclude_predicates: tuple[str, ...] = (),
) -> dict[str, Any] | None:
    """Breadth-first entity neighbourhood with explicit truncation.

    Only object-valued assertions become edges; literal assertions stay on
    the entity detail view. Expansion is deterministic (contested edges
    first, then predicate/object), so the same request always returns the
    same bounded view.
    """
    if connection.execute(
        "SELECT 1 FROM entities WHERE entity_id = ?", (entity_id,)
    ).fetchone() is None:
        return None
    depth = max(1, min(int(depth), 2))
    cap = _cap(max_nodes, MAX_NODES)
    excluded = set(exclude_predicates)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    seen_edges: set[str] = set()
    frontier = [entity_id]
    truncated = False
    for level in range(depth + 1):
        next_frontier: list[str] = []
        for current in frontier:
            if current not in nodes:
                row = connection.execute(
                    f"SELECT {_entity_columns(connection)} FROM entities "
                    "WHERE entity_id = ?",
                    (current,),
                ).fetchone()
                if row is not None:
                    nodes[current] = {**_entity(row), "depth": level}
            if level == depth:
                continue
            for direction, where in (
                ("out", "a.subject_id = ?"),
                ("in", "a.object_id = ?"),
            ):
                for assertion in _assertions(
                    connection, where, [current], MAX_LIMIT * 5
                ):
                    if assertion["object_id"] is None:
                        continue
                    if assertion["predicate"] in excluded:
                        continue
                    if assertion["assertion_id"] in seen_edges:
                        continue
                    neighbour = (
                        assertion["object_id"]
                        if direction == "out"
                        else assertion["subject_id"]
                    )
                    if neighbour not in nodes and len(nodes) >= cap:
                        truncated = True
                        continue
                    seen_edges.add(assertion["assertion_id"])
                    edges.append(
                        {
                            "assertion_id": assertion["assertion_id"],
                            "subject_id": assertion["subject_id"],
                            "predicate": assertion["predicate"],
                            "object_id": assertion["object_id"],
                            "status": assertion["status"],
                            "source": assertion["source"],
                        }
                    )
                    if neighbour not in nodes and neighbour not in next_frontier:
                        next_frontier.append(neighbour)
        frontier = next_frontier
    # Materialise neighbour node records discovered as edge endpoints.
    for edge in edges:
        for endpoint in (edge["subject_id"], edge["object_id"]):
            if endpoint not in nodes:
                row = connection.execute(
                    f"SELECT {_entity_columns(connection)} FROM entities "
                    "WHERE entity_id = ?",
                    (endpoint,),
                ).fetchone()
                if row is not None:
                    nodes[endpoint] = {**_entity(row), "depth": depth}
    return {
        "root": entity_id,
        "depth": depth,
        "nodes": sorted(nodes.values(), key=lambda n: (n["depth"], n["entity_id"])),
        "edges": edges,
        "truncated": truncated,
        "excluded_predicates": sorted(excluded),
    }


def contested_queue(
    connection: Any, *, limit: int = 25
) -> list[dict[str, Any]]:
    """Subjects with contested assertions, most-contested first."""
    rows = connection.execute(
        "SELECT a.subject_id, e.entity_type, e.canonical_name, "
        "COUNT(*) AS contested_assertions, "
        "COUNT(DISTINCT a.predicate) AS contested_predicates "
        "FROM assertions a LEFT JOIN entities e ON e.entity_id = a.subject_id "
        "WHERE a.status = 'contested' GROUP BY a.subject_id "
        "ORDER BY contested_assertions DESC, a.subject_id LIMIT ?",
        (_cap(limit),),
    ).fetchall()
    queue = []
    for row in rows:
        item = dict(row)
        item["values"] = [
            dict(r)
            for r in connection.execute(
                "SELECT predicate, literal_value, object_id, s.source "
                "FROM assertions a JOIN source_records s "
                "ON s.source_record_id = a.source_record_id "
                "WHERE a.subject_id = ? AND a.status = 'contested' "
                "ORDER BY predicate, literal_value, s.source",
                (row["subject_id"],),
            )
        ]
        queue.append(item)
    return queue


def _load(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def evaluation_dashboard(reports_dir: Path, data_dir: Path | None = None) -> dict[str, Any]:
    """Re-shape earlier steps' report JSON into dashboard panels.

    Values are copied verbatim; each panel keeps its source file and its
    limitations so the UI cannot quote a number without its caveat.
    """
    reports_dir = Path(reports_dir)
    panels: list[dict[str, Any]] = []

    def panel(panel_id: str, title: str, source: str, data: Any,
              limitations: list[str]) -> None:
        panels.append(
            {"id": panel_id, "title": title, "source": source,
             "status": "ok" if data is not None else "missing",
             "data": data, "limitations": limitations}
        )

    evaluation = _load(reports_dir / "evaluation_results.json")
    panel(
        "repair_benchmark", "Controlled-corruption repair benchmark (6.10)",
        "reports/evaluation_results.json",
        None if evaluation is None else {
            "benchmark_version": evaluation.get("benchmark_version"),
            "methods": {
                name: {k: m.get(k) for k in (
                    "cases", "exact_repair_accuracy", "action_accuracy",
                    "human_routing_rate")}
                for name, m in evaluation.get("methods", {}).items()
            },
        },
        [] if evaluation is None else evaluation.get("limitations", []),
    )

    ml = _load(reports_dir / "ml_baseline_results.json")
    panel(
        "ml_baseline", "Embedding / ML baseline and ablations (6.17)",
        "reports/ml_baseline_results.json",
        None if ml is None else {
            "test_exact_repair_accuracy": {
                name: cfg.get("test", {}).get("exact_repair_accuracy")
                for name, cfg in ml.get("configs", {}).items()
            }
        },
        [] if ml is None else ml.get("limitations", []),
    )

    qa = _load(reports_dir / "downstream_qa_results.json")
    panel(
        "downstream_qa", "Downstream QA + source attribution (6.19)",
        "reports/downstream_qa_results.json",
        None if qa is None else {
            "questions": qa.get("questions"),
            "gold_behaviours": qa.get("gold_behaviours"),
            "strategies": qa.get("strategies"),
            "leave_one_source_out": qa.get("leave_one_source_out"),
        },
        [] if qa is None else qa.get("limitations", []),
    )

    rdf = _load(reports_dir / "rdf_validation_report.json")
    panel(
        "rdf_shacl", "RDF export + SHACL validation (6.18)",
        "reports/rdf_validation_report.json", rdf, [],
    )

    natural = None
    if data_dir is not None:
        natural = _load(Path(data_dir) / "natural_conflicts" / "manifest.json")
    panel(
        "natural_conflicts", "Natural-conflict benchmark (6.16, unlabelled)",
        "data/natural_conflicts/manifest.json",
        None if natural is None else {
            "pool_cases": natural.get("pool_cases"),
            "cases": natural.get("cases"),
            "labelled": natural.get("labelled"),
            "cases_by_category": natural.get("cases_by_category"),
        },
        [] if natural is None else natural.get("limitations", []),
    )
    reliability = _load(reports_dir / "reliability_results.json")
    panel(
        "reliability", "Source reliability + corroboration (6.28)",
        "reports/reliability_results.json",
        None if reliability is None else {
            "cases": reliability.get("cases"),
            "scenarios": {
                name: {
                    method: {
                        key: values.get(key)
                        for key in ("exact_accuracy", "human_routing_rate",
                                    "auto_harmful_rate")
                    }
                    for method, values in scenario.get("methods", {}).items()
                    if method in {"full_hybrid", "reliability_aware", "rule_only"}
                }
                for name, scenario in reliability.get("scenarios", {}).items()
            },
        },
        [] if reliability is None else reliability.get("limitations", []),
    )

    triage = _load(reports_dir / "reliability_triage_results.json")
    panel(
        "reliability_triage", "Natural-conflict reliability triage (6.29, unlabelled)",
        "reports/reliability_triage_results.json",
        None if triage is None else {
            "cases": triage.get("cases"),
            "accuracy_claimable": triage.get("accuracy_claimable"),
            "adjudication": triage.get("adjudication"),
            "triage": triage.get("triage"),
            "downstream_qa": triage.get("downstream_qa"),
        },
        [] if triage is None else triage.get("limitations", []),
    )

    embeddings = _load(reports_dir / "embedding_results.json")
    panel(
        "lexical_embeddings", "Lexical-hash candidate retrieval (6.30)",
        "reports/embedding_results.json",
        None if embeddings is None else {
            "model": embeddings.get("model"),
            "dimension": embeddings.get("dimension"),
            "candidate_pool_entities": embeddings.get("candidate_pool_entities"),
            "graph_rows": embeddings.get("graph_population", {}).get("rows"),
            "natural_variant_test": embeddings.get("tasks", {})
                .get("natural_variant", {}).get("test", {}),
            "transformed_exact_test": embeddings.get("tasks", {})
                .get("transformed_exact", {}).get("test", {}),
        },
        [] if embeddings is None else embeddings.get("limitations", []),
    )

    deployment = _load(reports_dir / "deployment_parity_results.json")
    panel(
        "deployment_parity", "PostgreSQL / API parity (6.31)",
        "reports/deployment_parity_results.json",
        None if deployment is None else {
            "migration_rows": deployment.get("migration_plan", {}).get("total_rows"),
            "embedding_rows": deployment.get("embedding_plan", {}).get("rows"),
            "environment": deployment.get("environment"),
            "live_postgres": deployment.get("live_postgres"),
        },
        [] if deployment is None else deployment.get("limitations", []),
    )

    return {"panels": panels}


def build_explorer_payload(
    db_path: Path,
    reports_dir: Path,
    data_dir: Path | None = None,
    *,
    contested_limit: int = 12,
    max_nodes: int = 48,
) -> dict[str, Any]:
    """Deterministic, bounded payload for the static GitHub Pages demo.

    The static site cannot query the 77 MB SQLite graph, so it ships this
    snapshot: full-graph summary counts, the evaluation panels, the top
    contested subjects with their competing values/sources, and one
    bounded neighbourhood per contested example. ``cites`` edges are
    excluded from neighbourhoods (they would crowd out every other
    predicate) and that exclusion is recorded in the payload.
    """
    connection = connect_readonly(db_path)
    try:
        queue = contested_queue(connection, limit=contested_limit)
        examples = []
        for item in queue:
            detail = entity_detail(connection, item["subject_id"], limit=60)
            hood = neighbourhood(
                connection, item["subject_id"], depth=1,
                max_nodes=max_nodes, exclude_predicates=("cites",),
            )
            examples.append(
                {"queue": item, "detail": detail, "neighbourhood": hood}
            )
        return {
            "summary": graph_summary(connection),
            "dashboard": evaluation_dashboard(reports_dir, data_dir),
            "contested_examples": examples,
            "notes": [
                "Static snapshot generated by scripts/build_explorer.py; "
                "counts cover the full graph, examples are bounded.",
                "Neighbourhoods exclude 'cites' edges and cap nodes; "
                "truncated=true means the view is partial.",
                "Contested/unknown assertions are shown with status and "
                "source, never merged into a single settled value.",
            ],
        }
    finally:
        connection.close()
