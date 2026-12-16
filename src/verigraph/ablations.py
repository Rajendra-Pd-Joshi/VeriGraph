"""Component ablations and statistical analysis for repair evaluation.

The controlled-corruption benchmark is intentionally regular, so these
ablations are diagnostic rather than evidence of real-world accuracy.  They
separate three effects that the headline hybrid score otherwise bundles
together: provenance evidence, deterministic validation, and selective human
routing.  Expected repairs are used only for scoring and failure taxonomy.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from verigraph.evaluation import _exact, hybrid, rule_only

Proposal = dict[str, Any]
Method = Callable[[dict[str, Any]], Proposal]

HIGH_RISK_TYPES = {"false_merge", "wrong_affiliation"}


def _copy(proposal: Proposal) -> Proposal:
    return dict(proposal)


def full_hybrid(case: dict[str, Any]) -> Proposal:
    return _copy(hybrid(case))


def no_provenance(case: dict[str, Any]) -> Proposal:
    """Generate without evidence, then apply the evidence validator.

    Wrong-affiliation repair cannot identify its target.  Other proposals are
    also blocked because a repair without provenance references is not allowed
    to auto-apply; they become human-review ``no_change`` proposals.
    """

    blind_case = {**case, "evidence": []}
    proposal = _copy(hybrid(blind_case))
    if proposal["action"] != "no_change":
        return {"action": "no_change", "route": "human", "confidence": 0.3}
    proposal["route"] = "human"
    return proposal


def no_validator(case: dict[str, Any]) -> Proposal:
    """Use evidence for generation but skip deterministic proposal validation.

    On this clean benchmark the deterministic generator emits structurally
    valid proposals, so this ablation is expected to match the full system.
    That null result is reported rather than hidden.
    """

    if case.get("evidence"):
        return _copy(hybrid(case))
    proposal = _copy(rule_only(case))
    if case["case_type"] in HIGH_RISK_TYPES:
        proposal["route"] = "human"
        proposal["confidence"] = min(proposal["confidence"], 0.85)
    return proposal


def no_human_routing(case: dict[str, Any]) -> Proposal:
    """Keep the full proposal but auto-apply every actionable repair."""

    proposal = _copy(hybrid(case))
    if proposal["action"] != "no_change":
        proposal["route"] = "auto"
    return proposal


def no_evidence_generation(case: dict[str, Any]) -> Proposal:
    """Rule-only generation with the full system's routing policy."""

    proposal = _copy(rule_only(case))
    if case["case_type"] in HIGH_RISK_TYPES:
        proposal["route"] = "human"
    return proposal


METHODS: dict[str, Method] = {
    "rule_only": lambda case: _copy(rule_only(case)),
    "full_hybrid": full_hybrid,
    "no_provenance": no_provenance,
    "no_validator": no_validator,
    "no_human_routing": no_human_routing,
    "no_evidence_generation": no_evidence_generation,
}


def stress_cases(cases: list[dict[str, Any]], scenario: str) -> list[dict[str, Any]]:
    """Deterministically transform cases without changing expected repairs.

    Scenarios isolate context ambiguity, missing provenance, and semantically
    misleading provenance.  They are stress tests derived from the controlled
    benchmark, not a substitute for labelled natural conflicts.
    """

    if scenario not in {
        "clean",
        "ambiguous_context",
        "evidence_dropout",
        "misleading_evidence",
    }:
        raise ValueError(f"unknown stress scenario: {scenario}")
    transformed = copy.deepcopy(cases)
    for case in transformed:
        case_type = case["case_type"]
        corrupted = case["corrupted_assertion"]
        evidence = case.get("evidence", [])
        first = evidence[0] if evidence else {}
        if scenario == "evidence_dropout":
            case["evidence"] = []
        elif scenario == "ambiguous_context":
            if case_type == "duplicate_researcher":
                case["work"]["authors"].insert(
                    0,
                    {
                        "entity_id": corrupted["object_id"] + "#decoy",
                        "entity_type": "Researcher",
                        "identifiers": {},
                        "name": corrupted.get("object_name"),
                    },
                )
            elif case_type == "false_merge":
                corrupted["merged_researcher_ids"] = corrupted[
                    "merged_researcher_ids"
                ][:1]
            elif case_type == "identifier_error":
                case["work"]["doi"] = corrupted.get("literal_value")
            elif case_type == "venue_date_conflict":
                if corrupted.get("predicate") == "published_in":
                    case["work"]["venues"].insert(
                        0,
                        {
                            "entity_id": corrupted.get("object_id", "venue:decoy"),
                            "entity_type": "Venue",
                            "identifiers": {},
                            "name": "Decoy venue",
                        },
                    )
                else:
                    case["work"]["publication_year"] = corrupted.get("literal_value")
            elif case_type == "unsupported_assertion":
                corrupted["evidence"] = [{"type": "unverified_claim"}]
        elif scenario == "misleading_evidence" and first:
            if case_type == "duplicate_researcher" and first.get("researcher"):
                first["researcher"]["entity_id"] = corrupted["object_id"] + "#decoy"
            elif case_type == "false_merge" and len(first.get("researchers", [])) > 1:
                first["researchers"][1]["entity_id"] = (
                    first["researchers"][1]["entity_id"] + "#decoy"
                )
            elif case_type == "identifier_error":
                first["doi"] = corrupted.get("literal_value")
            elif case_type == "venue_date_conflict":
                if corrupted.get("predicate") == "published_in" and first.get("venues"):
                    first["venues"][0]["entity_id"] = corrupted.get(
                        "object_id", "venue:decoy"
                    )
                else:
                    first["year"] = corrupted.get("literal_value")
            elif case_type == "unsupported_assertion":
                first["type"] = "supporting_source_record"
                corrupted["evidence"] = [{"type": "unverified_claim"}]
            elif case_type == "wrong_affiliation" and first.get("institution"):
                first["institution"]["entity_id"] = corrupted["object_id"]
    return transformed


def _failure_kind(proposal: Proposal, expected: dict[str, Any]) -> str:
    if _exact(proposal, expected):
        return "exact"
    if proposal["action"] == "no_change":
        return "abstained_no_change"
    if proposal["action"] != expected["action"]:
        return "wrong_action"
    return "wrong_target"


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _calibration(rows: list[dict[str, Any]], bins: int = 10) -> dict[str, float]:
    """Expected calibration error and Brier score for proposal confidence."""

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        index = min(bins - 1, int(row["confidence"] * bins))
        grouped[index].append(row)
    ece = 0.0
    for group in grouped.values():
        accuracy = _mean([float(row["exact"]) for row in group]) or 0.0
        confidence = _mean([row["confidence"] for row in group]) or 0.0
        ece += len(group) / len(rows) * abs(accuracy - confidence)
    brier = _mean(
        [(row["confidence"] - float(row["exact"])) ** 2 for row in rows]
    )
    return {"expected_calibration_error": ece, "brier_score": brier or 0.0}


def _cluster_bootstrap_ci(
    rows: list[dict[str, Any]],
    *,
    resamples: int = 2000,
    seed: str = "verigraph-ablation-bootstrap-v1",
) -> dict[str, Any]:
    """Percentile CI resampling work clusters, not individual cases."""

    clusters: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        clusters[row["work_id"]].append(row["exact"])
    cluster_values = list(clusters.values())
    rng = random.Random(seed)
    estimates: list[float] = []
    for _ in range(resamples):
        correct = total = 0
        for _ in cluster_values:
            sampled = cluster_values[rng.randrange(len(cluster_values))]
            correct += sum(sampled)
            total += len(sampled)
        estimates.append(correct / total)
    estimates.sort()
    lower = estimates[int(0.025 * (resamples - 1))]
    upper = estimates[int(0.975 * (resamples - 1))]
    return {
        "clusters": len(cluster_values),
        "resamples": resamples,
        "seed": seed,
        "exact_accuracy_95_ci": [lower, upper],
    }


def _summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    auto = [row for row in rows if row["route"] == "auto"]
    routed = [row for row in rows if row["route"] == "human"]
    by_type: dict[str, dict[str, Any]] = {}
    for case_type in sorted({row["case_type"] for row in rows}):
        group = [row for row in rows if row["case_type"] == case_type]
        by_type[case_type] = {
            "cases": len(group),
            "exact_accuracy": _mean([float(row["exact"]) for row in group]),
            "human_routing_rate": _mean(
                [float(row["route"] == "human") for row in group]
            ),
        }
    return {
        "cases": len(rows),
        "exact_accuracy": _mean([float(row["exact"]) for row in rows]),
        "action_accuracy": _mean(
            [float(row["action"] == row["expected_action"]) for row in rows]
        ),
        "human_routing_rate": len(routed) / len(rows),
        "auto_coverage": len(auto) / len(rows),
        "auto_exact_accuracy": _mean([float(row["exact"]) for row in auto]),
        "auto_harmful_rate": _mean(
            [float(not row["exact"] and row["action"] != "no_change") for row in auto]
        ),
        "routed_exact_accuracy": _mean([float(row["exact"]) for row in routed]),
        "reviews_per_exact_repair": (
            len(routed) / sum(row["exact"] for row in rows)
            if any(row["exact"] for row in rows)
            else None
        ),
        "calibration": _calibration(rows),
        "bootstrap": _cluster_bootstrap_ci(rows),
        "failure_taxonomy": dict(sorted(Counter(row["failure"] for row in rows).items())),
        "by_type": by_type,
    }


def _rows_for_method(cases: list[dict[str, Any]], method: Method) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        proposal = method(case)
        expected = case["expected_repair"]
        rows.append(
            {
                "case_id": case["case_id"],
                "case_type": case["case_type"],
                "split": case["split"],
                "work_id": case["work"]["entity_id"],
                "action": proposal["action"],
                "expected_action": expected["action"],
                "route": proposal.get("route", "human"),
                "confidence": float(proposal.get("confidence", 0.0)),
                "exact": _exact(proposal, expected),
                "failure": _failure_kind(proposal, expected),
            }
        )
    return rows


def _mcnemar_exact(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact two-sided McNemar test for paired exact-repair outcomes."""

    left_by_id = {row["case_id"]: row["exact"] for row in left}
    right_by_id = {row["case_id"]: row["exact"] for row in right}
    left_only = sum(
        left_by_id[case_id] and not right_by_id[case_id] for case_id in left_by_id
    )
    right_only = sum(
        right_by_id[case_id] and not left_by_id[case_id] for case_id in left_by_id
    )
    discordant = left_only + right_only
    if discordant == 0:
        p_value = 1.0
    else:
        tail = sum(
            math.comb(discordant, k) for k in range(min(left_only, right_only) + 1)
        ) / (2**discordant)
        p_value = min(1.0, 2 * tail)
    return {
        "left_correct_right_wrong": left_only,
        "right_correct_left_wrong": right_only,
        "discordant_pairs": discordant,
        "exact_two_sided_p_value": p_value,
    }


def _routing_policies(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare equal-budget routing policies over full-hybrid proposals."""

    budget = sum(row["route"] == "human" for row in rows)

    def hash_rank(row: dict[str, Any]) -> str:
        return hashlib.sha256(
            f"verigraph-routing-v1:{row['case_id']}".encode()
        ).hexdigest()

    policies = {
        "uncertainty_plus_impact": sorted(
            rows,
            key=lambda row: (
                row["case_type"] not in HIGH_RISK_TYPES,
                row["confidence"],
                row["case_id"],
            ),
        )[:budget],
        "confidence_only": sorted(
            rows, key=lambda row: (row["confidence"], row["case_id"])
        )[:budget],
        "deterministic_random": sorted(rows, key=hash_rank)[:budget],
    }
    result: dict[str, Any] = {"review_budget": budget, "policies": {}}
    all_ids = {row["case_id"] for row in rows}
    for name, routed in policies.items():
        routed_ids = {row["case_id"] for row in routed}
        auto = [row for row in rows if row["case_id"] in all_ids - routed_ids]
        result["policies"][name] = {
            "routed_cases": len(routed),
            "routed_exact_accuracy": _mean([float(row["exact"]) for row in routed]),
            "auto_exact_accuracy": _mean([float(row["exact"]) for row in auto]),
            "auto_harmful_rate": _mean(
                [
                    float(not row["exact"] and row["action"] != "no_change")
                    for row in auto
                ]
            ),
            "routed_case_types": dict(
                sorted(Counter(row["case_type"] for row in routed).items())
            ),
        }
    return result


def run_ablations(cases: list[dict[str, Any]]) -> dict[str, Any]:
    if not cases:
        raise ValueError("cases must be non-empty")
    rows_by_method = {
        name: _rows_for_method(cases, method) for name, method in METHODS.items()
    }
    return {
        "benchmark_version": "0.1.0",
        "cases": len(cases),
        "methods": {
            name: _summarise(rows) for name, rows in rows_by_method.items()
        },
        "paired_tests": {
            "full_hybrid_vs_rule_only": _mcnemar_exact(
                rows_by_method["full_hybrid"], rows_by_method["rule_only"]
            ),
            "full_hybrid_vs_no_evidence_generation": _mcnemar_exact(
                rows_by_method["full_hybrid"],
                rows_by_method["no_evidence_generation"],
            ),
        },
        "routing": _routing_policies(rows_by_method["full_hybrid"]),
        "stress_scenarios": {
            scenario: {
                name: _summarise(_rows_for_method(stress_cases(cases, scenario), method))
                for name, method in METHODS.items()
            }
            for scenario in (
                "ambiguous_context",
                "evidence_dropout",
                "misleading_evidence",
            )
        },
        "limitations": [
            "Controlled corruptions are regular and metadata-separable; 100% is a synthetic ceiling, not real-world accuracy.",
            "Confidence values are hand-set policy scores, not learned probabilities; calibration statistics diagnose that mismatch.",
            "The no-validator ablation is a null result on clean deterministic proposals and does not measure protection against malformed LLM output.",
            "Bootstrap intervals resample work clusters but cannot correct benchmark-construction bias.",
            "Natural-conflict cases remain unlabelled, so no ablation accuracy is claimed there.",
            "Stress scenarios are deterministic transformations of controlled cases; misleading-evidence results show that provenance presence is not provenance truth.",
        ],
    }


def run_ablations_file(cases_path: Path, output_path: Path) -> dict[str, Any]:
    cases = [json.loads(line) for line in cases_path.open(encoding="utf-8") if line.strip()]
    results = run_ablations(cases)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return results
