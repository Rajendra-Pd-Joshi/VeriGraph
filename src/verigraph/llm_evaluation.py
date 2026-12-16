"""LLM-only and LangGraph+LLM benchmark evaluation."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from verigraph.evaluation import _exact
from verigraph.gateway import OpenRouterGateway


def evaluate_llm(
    cases_path: Path,
    output_path: Path,
    *,
    split: str = "test",
    limit: int | None = None,
    gateway: OpenRouterGateway | None = None,
    budget_usd: float | None = None,
) -> dict[str, Any]:
    cases = [
        json.loads(line)
        for line in cases_path.open(encoding="utf-8")
        if json.loads(line)["split"] == split
    ]
    if limit:
        cases = cases[:limit]
    gateway = gateway or OpenRouterGateway()
    rows: list[dict[str, Any]] = []
    by_type: dict[str, list[bool]] = defaultdict(list)
    total_cost = 0.0
    stopped_reason = None
    for case in cases:
        if budget_usd is not None and total_cost >= budget_usd:
            stopped_reason = "budget_cap_reached"
            break
        try:
            proposal = gateway.propose(case)
            result = gateway.last_result
            exact = _exact(proposal, case["expected_repair"])
            usage = result.usage if result else {}
            cost = float(usage.get("cost", 0) or 0)
            total_cost += cost
            row = {
                "case_id": case["case_id"],
                "case_type": case["case_type"],
                "proposal": proposal,
                "exact": exact,
                "model": result.model if result else None,
                "usage": usage,
                "latency_ms": result.latency_ms if result else None,
                "attempts": result.attempts if result else None,
            }
        except Exception as exc:  # recorded as a failed repair, never hidden
            exact = False
            row = {
                "case_id": case["case_id"],
                "case_type": case["case_type"],
                "proposal": {"action": "no_change", "route": "human", "confidence": 0},
                "exact": False,
                "error": type(exc).__name__,
            }
        by_type[case["case_type"]].append(exact)
        rows.append(row)

    summary = {
        "benchmark_version": "0.1.0",
        "split": split,
        "cases": len(rows),
        "exact_repair_accuracy": sum(row["exact"] for row in rows) / max(1, len(rows)),
        "human_routing_rate": sum(
            row["proposal"].get("route") == "human" for row in rows
        )
        / max(1, len(rows)),
        "models_used": dict(Counter(row.get("model") for row in rows if row.get("model"))),
        "total_cost_usd": total_cost,
        "budget_usd": budget_usd,
        "stopped_reason": stopped_reason,
        "requested_cases": len(cases),
        "by_type": {
            case_type: sum(values) / len(values)
            for case_type, values in sorted(by_type.items())
        },
        "rows": rows,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return {key: value for key, value in summary.items() if key != "rows"}
