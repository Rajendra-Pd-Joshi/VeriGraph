"""Repair baselines and evaluation harness.

Rule-only sees work context and the corrupted assertion. Hybrid also sees
provenance evidence and routes high-risk identity/affiliation repairs to a
human. Neither method receives the expected repair.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

Proposal = dict[str, Any]


def _proposal(action: str, *, route: str = "auto", confidence: float = 0.9, **target: Any) -> Proposal:
    return {"action": action, "route": route, "confidence": confidence, **target}


def rule_only(case: dict[str, Any]) -> Proposal:
    corrupted = case["corrupted_assertion"]
    work = case["work"]
    case_type = case["case_type"]
    if case_type == "duplicate_researcher":
        match = next(
            (author for author in work["authors"] if author["name"] == corrupted.get("object_name")),
            None,
        )
        if match:
            return _proposal("merge", target_id=match["entity_id"])
    elif case_type == "false_merge":
        return _proposal("split", target_ids=corrupted["merged_researcher_ids"])
    elif case_type == "identifier_error":
        return _proposal("replace", target_value=work.get("doi"))
    elif case_type == "venue_date_conflict":
        if corrupted["predicate"] == "published_in" and work.get("venues"):
            return _proposal("replace", target_id=work["venues"][0]["entity_id"])
        return _proposal("replace", target_value=work.get("publication_year"))
    elif case_type == "unsupported_assertion":
        if not corrupted.get("evidence"):
            return _proposal("reject")
    return _proposal("no_change", route="human", confidence=0.4)


def hybrid(case: dict[str, Any]) -> Proposal:
    """Evidence-aware repair generation plus the provenance gate.

    Provenance is not only an affiliation lookup: when the surrounding work
    context is ambiguous or corrupted, the recorded source evidence identifies
    the researcher, split targets, DOI, venue/year, or absence of support.
    """

    proposal = rule_only(case)
    evidence = case.get("evidence", [])
    first = evidence[0] if evidence else {}
    case_type = case["case_type"]
    if case_type == "wrong_affiliation":
        original = first.get("institution", {})
        if original.get("entity_id"):
            return _proposal(
                "replace",
                target_id=original["entity_id"],
                route="human",
                confidence=0.85,
            )
    elif case_type == "duplicate_researcher":
        researcher = first.get("researcher", {})
        if researcher.get("entity_id"):
            proposal = _proposal("merge", target_id=researcher["entity_id"])
    elif case_type == "false_merge":
        researchers = first.get("researchers", [])
        target_ids = [item["entity_id"] for item in researchers if item.get("entity_id")]
        if target_ids:
            proposal = _proposal(
                "split", target_ids=target_ids, route="human", confidence=0.8
            )
        else:
            proposal["route"] = "human"
            proposal["confidence"] = 0.8
    elif case_type == "identifier_error" and first.get("doi"):
        proposal = _proposal("replace", target_value=first["doi"])
    elif case_type == "venue_date_conflict":
        if case["corrupted_assertion"].get("predicate") == "published_in":
            venues = first.get("venues", [])
            if venues and venues[0].get("entity_id"):
                proposal = _proposal("replace", target_id=venues[0]["entity_id"])
        elif first.get("year"):
            proposal = _proposal("replace", target_value=first["year"])
    elif case_type == "unsupported_assertion":
        if first.get("type") == "no_supporting_source_record":
            proposal = _proposal("reject")
    if proposal["action"] != "no_change" and not evidence:
        return _proposal("no_change", route="human", confidence=0.3)
    return proposal


METHODS: dict[str, Callable[[dict[str, Any]], Proposal]] = {
    "rule_only": rule_only,
    "hybrid": hybrid,
}


def _exact(proposal: Proposal, expected: dict[str, Any]) -> bool:
    if proposal["action"] != expected["action"]:
        return False
    for key in ("target_id", "target_ids", "target_value"):
        if key in expected and proposal.get(key) != expected[key]:
            return False
    return True


def evaluate(cases: list[dict[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for method_name, method in METHODS.items():
        by_split: dict[str, list[bool]] = defaultdict(list)
        by_type: dict[str, list[bool]] = defaultdict(list)
        action_correct = 0
        routed = 0
        unsupported = 0
        false_merge_errors = 0
        for case in cases:
            proposal = method(case)
            exact = _exact(proposal, case["expected_repair"])
            by_split[case["split"]].append(exact)
            by_type[case["case_type"]].append(exact)
            action_correct += proposal["action"] == case["expected_repair"]["action"]
            routed += proposal["route"] == "human"
            unsupported += (
                case["case_type"] == "unsupported_assertion"
                and proposal["action"] != "reject"
            )
            false_merge_errors += (
                case["case_type"] == "false_merge" and not exact
            )
        exact_total = sum(sum(values) for values in by_split.values())
        results[method_name] = {
            "cases": len(cases),
            "exact_repair_accuracy": exact_total / len(cases),
            "action_accuracy": action_correct / len(cases),
            "human_routing_rate": routed / len(cases),
            "unsupported_assertion_error_rate": unsupported
            / max(1, sum(case["case_type"] == "unsupported_assertion" for case in cases)),
            "false_merge_error_rate": false_merge_errors
            / max(1, sum(case["case_type"] == "false_merge" for case in cases)),
            "by_split": {
                split: sum(values) / len(values)
                for split, values in sorted(by_split.items())
            },
            "by_type": {
                case_type: sum(values) / len(values)
                for case_type, values in sorted(by_type.items())
            },
        }
    return results


def evaluate_file(cases_path: Path, output_path: Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in cases_path.open(encoding="utf-8")]
    results = {
        "benchmark_version": "0.1.0",
        "methods": evaluate(cases),
        "limitations": [
            "Controlled corruption is easier than natural cross-source conflict.",
            "Hybrid receives provenance evidence; rule-only does not.",
            "LLM-only baseline is not included in this run.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return results
