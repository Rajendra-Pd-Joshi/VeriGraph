"""Reliability/corroboration triage for natural conflicts and downstream QA.

Step 6.29.  Step 6.28 showed corroboration gating works on synthetic
stress cases; this module applies the same ideas where there is *no*
ground truth: the 390 unlabelled natural-conflict cases (Step 6.16) and
downstream QA over the real assertion store (Step 6.19).

What triage does:

- groups each case's assertions by claimed value and scores every value
  by distinct-source corroboration (capped empirical source weights),
  assertion status, identifier validity, and -- for unresolved
  affiliations -- candidate-name similarity to the affiliation string;
- assigns a *triage band* (benign-variant candidate, corroborated
  leader, balanced conflict, insufficient corroboration, needs external
  evidence, identifier risk) and a transparent adjudication priority;
- ranks contested downstream-QA values by support while still flagging
  them as contested -- reliability ranks, it never settles a contest.

What triage never does: predict an adjudication label, auto-close a
case, choose an affiliation candidate, or claim accuracy.  Every case
still needs a human adjudicator; triage only orders the queue and says
what kind of evidence would resolve it.  Evaluation here is therefore
coverage, band/margin distributions, weight/status ablations, and
leave-one-source-out stability -- not accuracy, because 0/390 natural
cases are labelled.

Source weights are shrunk (``0.50 + 0.40 * posterior``, max 0.90): the
empirical profile (Step 6.28) gives ROR/Wikidata posterior means near
1.0 only because they have almost no contested comparison surface, so
an unshrunk weight would manufacture confidence from absence of
disagreement.  Even shrunk, OpenAlex/Crossref weights nearly tie, so
contested-value margins are near zero and tied rankings are flagged
explicitly rather than presented as evidence-ordered.  A value asserted
by a single source can never become a corroborated leader on weight
alone (the affiliation name-similarity leader is the one exception, and
it is a suggestion for review, not a chosen candidate).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from verigraph.downstream_qa import _score_question, answer, build_questions, gold_answer
from verigraph.natural_conflicts import normalize_text, validate_adjudication
from verigraph.reliability import _entity_id_valid, empirical_source_profile

WEIGHT_CAP = 0.90
UNIFORM_WEIGHT = 0.60
STATUS_FACTORS = {"active": 1.0, "contested": 0.85, "unknown": 0.60}
LEADER_SUPPORT = 0.85
LEADER_MARGIN = 0.20
AFFILIATION_LEADER_SIMILARITY = 0.90
AFFILIATION_LEADER_MARGIN = 0.15

BANDS = (
    "benign_variant_candidate",
    "corroborated_leader",
    "balanced_conflict",
    "insufficient_corroboration",
    "needs_external_evidence",
    "identifier_risk",
)

# Adjudication priority base per band (higher = adjudicate sooner).
# Benign candidates are batch-reviewed last; identifier risk and
# balanced conflicts first.  Entropy/margin adjust within the band.
BAND_PRIORITY = {
    "identifier_risk": 0.90,
    "balanced_conflict": 0.80,
    "needs_external_evidence": 0.65,
    "insufficient_corroboration": 0.55,
    "corroborated_leader": 0.40,
    "benign_variant_candidate": 0.15,
}

SUGGESTED_ACTION = {
    "benign_variant_candidate": "batch-review last; likely variant/taxonomy difference, still needs a label",
    "corroborated_leader": "review the suggested leader first; corroboration is not a label",
    "balanced_conflict": "adjudicate with external evidence; sources are evenly matched",
    "insufficient_corroboration": "seek an independent source before adjudicating",
    "needs_external_evidence": "resolve from evidence outside the graph (dates, history, primary record)",
    "identifier_risk": "fix/verify the identifier first; do not adjudicate values until it is canonical",
}


def capped_source_weights(profile: dict[str, Any] | None) -> dict[str, float]:
    """Shrunk empirical weights ``0.50 + 0.40 * posterior`` (max 0.90)."""
    if not profile:
        return {}
    return {
        source: round(
            min(
                WEIGHT_CAP,
                0.50 + 0.40 * float(counts["reliability"]["posterior_mean"]),
            ),
            4,
        )
        for source, counts in profile.items()
    }


def _weight(source: str | None, weights: dict[str, float]) -> float:
    return weights.get(source or "", UNIFORM_WEIGHT)


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def value_support(
    assertions: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
    *,
    use_status: bool = True,
) -> list[dict[str, Any]]:
    """Score each distinct claimed value by corroboration.

    ``assertions`` items carry ``value``, ``source``, ``status`` and
    optionally ``object_id`` / ``name_similarity``.  Support combines
    distinct sources as ``1 - prod(1 - w)`` (repeated assertions from
    one source add nothing), scaled by the best status factor and, for
    affiliation candidates, name similarity.  A non-canonical object
    identifier caps support below the leader threshold.  Scores are
    policy scores for ranking, not probabilities of correctness:
    sources are not independent and can share upstream errors.
    """
    weights = weights or {}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assertion in assertions:
        grouped[str(assertion["value"])].append(assertion)
    scored = []
    for value, items in grouped.items():
        sources = sorted({item.get("source") for item in items if item.get("source")})
        support = 1.0
        for source in sources:
            support *= 1.0 - _weight(source, weights)
        support = 1.0 - support
        if use_status:
            support *= max(
                STATUS_FACTORS.get(item.get("status") or "unknown", 0.60)
                for item in items
            )
        similarities = [
            item["name_similarity"]
            for item in items
            if item.get("name_similarity") is not None
        ]
        similarity = max(similarities) if similarities else None
        if similarity is not None:
            support *= 0.35 + 0.65 * similarity
        identifier_valid = all(
            _entity_id_valid(item.get("object_id")) >= 0
            for item in items
            if item.get("object_id")
        )
        if not identifier_valid:
            support = min(support, LEADER_SUPPORT - 0.01)
        scored.append(
            {
                "value": value,
                "display": next(
                    (item.get("display") for item in items if item.get("display")),
                    value,
                ),
                "support": round(support, 4),
                "sources": sources,
                "distinct_sources": len(sources),
                "assertions": len(items),
                "statuses": sorted({item.get("status") or "unknown" for item in items}),
                "name_similarity": (
                    round(similarity, 4) if similarity is not None else None
                ),
                "identifier_valid": identifier_valid,
            }
        )
    return sorted(scored, key=lambda item: (-item["support"], item["value"]))


def _case_assertions(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise a natural-conflict case to comparable claimed values."""
    category = case["category"]
    affiliation = (case.get("context") or {}).get("affiliation_string") or ""
    normalised = []
    for assertion in case["assertions"]:
        if category == "affiliation_unresolved":
            name = assertion.get("object_name")
            normalised.append(
                {
                    "value": assertion.get("object_id") or "",
                    "display": name,
                    "source": assertion.get("source"),
                    "status": assertion.get("status"),
                    "object_id": assertion.get("object_id"),
                    # Unnamed candidates get similarity 0, not a free pass:
                    # most candidates are stubs and cannot be ranked by name.
                    "name_similarity": _similarity(affiliation, name or ""),
                }
            )
        elif category == "institution_inception_conflict":
            match = re.search(r"\d{4}", assertion.get("literal_value") or "")
            normalised.append(
                {
                    "value": match.group() if match else assertion.get("literal_value"),
                    "display": assertion.get("literal_value"),
                    "source": assertion.get("source"),
                    "status": assertion.get("status"),
                }
            )
        elif category in {"citation_temporal_anomaly", "inactive_institution_affiliation"}:
            # Auxiliary assertions (cites/status) are context, not rival
            # values; the category rules in triage_case handle these.
            continue
        else:
            normalised.append(
                {
                    "value": assertion.get("object_id")
                    or assertion.get("literal_value")
                    or "",
                    "display": assertion.get("object_name")
                    or assertion.get("literal_value"),
                    "source": assertion.get("source"),
                    "status": assertion.get("status"),
                    "object_id": assertion.get("object_id"),
                }
            )
    return [item for item in normalised if item["value"]]


def _benign_reason(case: dict[str, Any]) -> str | None:
    """Category-aware benign-variant signals (triage features, not labels)."""
    category, features = case["category"], case.get("features") or {}
    if category == "work_type_taxonomy" and features.get(
        "taxonomy_equivalent_candidate"
    ):
        return "work types are a known taxonomy-equivalent pair"
    if category == "title_variant" and (
        features.get("normalized_equal")
        or (features.get("title_similarity") or 0) >= 0.98
    ):
        return "titles are equal after normalisation or near-identical"
    if category == "institution_name_variant" and (
        features.get("name_similarity") or 0
    ) >= 0.92:
        return "institution names are near-identical variants"
    if category == "publication_year_conflict" and features.get("year_delta") == 1:
        return "years differ by one (online-first vs issue year is plausible)"
    if category == "institution_inception_conflict":
        deltas = [
            abs(features["ror_year"] - year)
            for year in features.get("wikidata_years", [])
        ]
        if deltas and min(deltas) <= 1:
            return "established/inception years differ by at most one"
    if category == "citation_temporal_anomaly":
        subject = features.get("subject_years") or []
        cited = features.get("cited_years") or []
        if subject and cited and min(cited) - max(subject) == 1:
            return "cited work is one year later (preprint/online-first is plausible)"
    return None


def _entropy(supports: list[float]) -> float:
    total = sum(supports)
    if total <= 0 or len(supports) < 2:
        return 0.0
    shares = [support / total for support in supports if support > 0]
    return round(
        -sum(share * math.log2(share) for share in shares) / math.log2(len(supports)),
        4,
    )


def triage_case(
    case: dict[str, Any],
    weights: dict[str, float] | None = None,
    *,
    use_status: bool = True,
    drop_source: str | None = None,
) -> dict[str, Any]:
    """Triage one unlabelled case.  Never predicts a label or auto-closes."""
    assertions = _case_assertions(case)
    if drop_source is not None:
        assertions = [a for a in assertions if a.get("source") != drop_source]
    ranked = value_support(assertions, weights, use_status=use_status)
    supports = [item["support"] for item in ranked]
    margin = round(
        supports[0] - supports[1], 4
    ) if len(supports) >= 2 else (supports[0] if supports else 0.0)
    leader = ranked[0] if ranked else None
    reasons: list[str] = []
    benign = _benign_reason(case) if drop_source is None else None

    if case["category"] == "inactive_institution_affiliation" and drop_source is None:
        band = "needs_external_evidence"
        reasons.append(
            "affiliation to an inactive institution needs affiliation/closure dates, "
            "which the graph does not carry"
        )
    elif any(not item["identifier_valid"] for item in ranked):
        band = "identifier_risk"
        reasons.append("a claimed object identifier is non-canonical or malformed")
    elif benign:
        band = "benign_variant_candidate"
        reasons.append(benign)
    elif not ranked:
        band = "insufficient_corroboration"
        reasons.append("no claimed values remain to corroborate")
    elif case["category"] == "affiliation_unresolved":
        if (
            leader
            and (leader["name_similarity"] or 0) >= AFFILIATION_LEADER_SIMILARITY
            and margin >= AFFILIATION_LEADER_MARGIN
        ):
            band = "corroborated_leader"
            reasons.append(
                "one candidate name closely matches the affiliation string; "
                "suggested for review, not chosen"
            )
        elif leader and (leader["name_similarity"] or 0) >= 0.70:
            band = "balanced_conflict"
            reasons.append("candidate names are too close to rank confidently")
        else:
            band = "insufficient_corroboration"
            reasons.append(
                "no candidate name matches well enough (most candidates are unnamed stubs)"
            )
    elif (
        leader
        and leader["distinct_sources"] >= 2
        and leader["support"] >= LEADER_SUPPORT
        and margin >= LEADER_MARGIN
    ):
        band = "corroborated_leader"
        reasons.append("leader is corroborated by at least two distinct sources")
    elif len(ranked) >= 2 and all(item["distinct_sources"] == 1 for item in ranked):
        # The common natural-conflict shape: one source per value.  Source
        # weights differ slightly, but that is disagreement exposure, not
        # evidence either value is right -- call it balanced, not a leader.
        band = "balanced_conflict"
        reasons.append("each value is asserted by a single source; no corroboration")
    elif len(ranked) == 1:
        band = "insufficient_corroboration"
        reasons.append("only one claimed value with no independent corroboration")
    else:
        band = "balanced_conflict"
        reasons.append("value supports are too close to separate")

    entropy = _entropy(supports)
    priority = min(1.0, BAND_PRIORITY[band] + 0.10 * entropy)
    return {
        "case_id": case["case_id"],
        "category": case["category"],
        "band": band,
        "priority": round(priority, 4),
        "leader": leader,
        "leader_tied": len(supports) >= 2 and margin == 0,
        "margin": margin,
        "entropy": entropy,
        "ranked_values": ranked,
        "reasons": reasons,
        "suggested_action": SUGGESTED_ACTION[band],
        # Explicit non-claims, asserted by tests and the report.
        "label_prediction": None,
        "auto_close": False,
        "auto_apply": False,
    }


def triage_cases(
    cases: list[dict[str, Any]], weights: dict[str, float] | None = None, **kwargs: Any
) -> list[dict[str, Any]]:
    return [triage_case(case, weights, **kwargs) for case in cases]


def adjudication_queue(triaged: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic queue: priority desc, case_id asc as tie-break."""
    return sorted(triaged, key=lambda item: (-item["priority"], item["case_id"]))


def _band_summary(triaged: list[dict[str, Any]]) -> dict[str, Any]:
    by_category: dict[str, Counter[str]] = defaultdict(Counter)
    for item in triaged:
        by_category[item["category"]][item["band"]] += 1
    margins = [item["margin"] for item in triaged]
    return {
        "cases": len(triaged),
        "bands": dict(sorted(Counter(item["band"] for item in triaged).items())),
        "by_category": {
            category: dict(sorted(counts.items()))
            for category, counts in sorted(by_category.items())
        },
        "mean_margin": round(sum(margins) / len(margins), 4) if margins else None,
        "mean_entropy": (
            round(sum(item["entropy"] for item in triaged) / len(triaged), 4)
            if triaged
            else None
        ),
        "queue_head": [
            {"case_id": item["case_id"], "category": item["category"],
             "band": item["band"], "priority": item["priority"]}
            for item in adjudication_queue(triaged)[:20]
        ],
    }


def leave_one_source_out_triage(
    cases: list[dict[str, Any]], weights: dict[str, float] | None = None
) -> dict[str, Any]:
    """Fragility check: drop each source in turn, count band/leader flips.

    A flip is not an error (there are no labels); it measures how much
    of the triage rests on a single source.  Two-source conflicts flip
    mechanically when one side is removed, which is itself the finding:
    corroboration is thin.
    """
    trials = band_flips = leader_flips = 0
    by_category: dict[str, dict[str, int]] = defaultdict(
        lambda: {"trials": 0, "band_flips": 0, "leader_flips": 0}
    )
    for case in cases:
        baseline = triage_case(case, weights)
        sources = sorted(
            {a.get("source") for a in _case_assertions(case) if a.get("source")}
        )
        for source in sources:
            dropped = triage_case(case, weights, drop_source=source)
            trials += 1
            bucket = by_category[case["category"]]
            bucket["trials"] += 1
            if dropped["band"] != baseline["band"]:
                band_flips += 1
                bucket["band_flips"] += 1
            base_leader = (baseline["leader"] or {}).get("value")
            drop_leader = (dropped["leader"] or {}).get("value")
            if drop_leader != base_leader:
                leader_flips += 1
                bucket["leader_flips"] += 1
    return {
        "excluded_categories": sorted(
            {case["category"] for case in cases} - set(by_category)
        ),
        "trials": trials,
        "band_flip_rate": round(band_flips / trials, 4) if trials else None,
        "leader_flip_rate": round(leader_flips / trials, 4) if trials else None,
        "by_category": {
            category: {
                **counts,
                "band_flip_rate": round(counts["band_flips"] / counts["trials"], 4),
                "leader_flip_rate": round(
                    counts["leader_flips"] / counts["trials"], 4
                ),
            }
            for category, counts in sorted(by_category.items())
        },
    }


def reliability_aware_answer(
    question: dict[str, Any], weights: dict[str, float] | None = None
) -> dict[str, Any]:
    """Downstream QA that ranks by support but never settles a contest.

    Behaviour matches ``provenance_aware`` by design (answer active,
    flag contested, abstain unknown-only); the added value is the
    support-ranked candidate list with sources, so a human sees *why*
    values are ordered and how close the contest is.  Unknown-only
    candidates are shown as ranked candidates, never claimed values.
    """
    base = answer(question, "provenance_aware")
    normalised = [
        {
            "value": assertion["object_id"] or assertion["literal_value"] or "",
            "display": assertion.get("object_name") or assertion["literal_value"],
            "source": assertion["source"],
            "status": assertion["status"],
            "object_id": assertion["object_id"],
        }
        for assertion in question["assertions"]
    ]
    ranked = value_support(
        [item for item in normalised if item["value"]], weights
    )
    supports = [item["support"] for item in ranked]
    margin = (
        round(supports[0] - supports[1], 4)
        if len(supports) >= 2
        else (supports[0] if supports else 0.0)
    )
    return {
        **base,
        "ranked_values": ranked,
        "margin": margin,
        "leader_tied": len(supports) >= 2 and margin == 0,
        "settled_despite_contest": False,
    }


def evaluate_reliability_qa(
    questions: list[dict[str, Any]], weights: dict[str, float] | None = None
) -> dict[str, Any]:
    strategies: dict[str, dict[str, Any]] = {}
    for name in ("provenance_aware", "naive_first", "reliability_aware"):
        rows = []
        for question in questions:
            prediction = (
                reliability_aware_answer(question, weights)
                if name == "reliability_aware"
                else answer(question, name)
            )
            rows.append(_score_question(question, gold_answer(question), prediction))
        claimed = sum(row["claimed_values"] for row in rows)
        strategies[name] = {
            "questions": len(rows),
            "behaviour_accuracy": round(
                sum(row["behaviour_correct"] for row in rows) / len(rows), 4
            ),
            "exact_accuracy": round(sum(row["exact"] for row in rows) / len(rows), 4),
            "unsupported_claim_rate": round(
                sum(row["unsupported_claims"] for row in rows) / claimed, 4
            )
            if claimed
            else 0.0,
        }
    contested = [q for q in questions if gold_answer(q)["behaviour"] == "flag_contested"]
    unknown = [q for q in questions if gold_answer(q)["behaviour"] == "abstain"]
    margins, ranked_coverage, tempting, tied = [], 0, 0, 0
    for question in contested:
        prediction = reliability_aware_answer(question, weights)
        margins.append(prediction["margin"])
        ranked_values = {item["value"] for item in prediction["ranked_values"]}
        ranked_coverage += set(gold_answer(question)["values"]) <= ranked_values
        # A large margin is where a naive reliability system would settle
        # the contest as fact.  Count it; do not do it.
        tempting += prediction["margin"] >= LEADER_MARGIN
        tied += prediction["leader_tied"]
    return {
        "strategies": strategies,
        "contested_questions": len(contested),
        "contested_mean_margin": (
            round(sum(margins) / len(margins), 4) if margins else None
        ),
        "contested_ranked_coverage": (
            round(ranked_coverage / len(contested), 4) if contested else None
        ),
        "contested_large_margin_not_settled": tempting,
        "contested_leader_tied": tied,
        "unknown_questions": len(unknown),
        "unknown_with_ranked_candidates": sum(
            bool(reliability_aware_answer(q, weights)["ranked_values"])
            for q in unknown
        ),
        "note": (
            "reliability_aware behaviour/exact match provenance_aware by "
            "construction; gold derives from assertion statuses, so this "
            "measures answering behaviour and ranking coverage, not "
            "factual accuracy. Contested values are ranked, never settled."
        ),
    }


def run_triage(
    cases: list[dict[str, Any]], *, database_path: Path | None = None
) -> dict[str, Any]:
    if not cases:
        raise ValueError("cases must be non-empty")
    profile = empirical_source_profile(database_path) if database_path else None
    weights = capped_source_weights(profile)
    triaged = triage_cases(cases, weights)
    uniform = triage_cases(cases, {source: UNIFORM_WEIGHT for source in weights})
    status_blind = triage_cases(cases, weights, use_status=False)
    results: dict[str, Any] = {
        "evaluation": "verigraph-reliability-triage",
        "version": "0.1.0",
        "cases": len(cases),
        "adjudication": validate_adjudication(cases),
        "accuracy_claimable": False,
        "policy": {
            "weight_cap": WEIGHT_CAP,
            "uniform_weight": UNIFORM_WEIGHT,
            "status_factors": STATUS_FACTORS,
            "leader_support": LEADER_SUPPORT,
            "leader_margin": LEADER_MARGIN,
            "affiliation_leader_similarity": AFFILIATION_LEADER_SIMILARITY,
            "affiliation_leader_margin": AFFILIATION_LEADER_MARGIN,
            "source_weights": weights,
        },
        "triage": _band_summary(triaged),
        "ablations": {
            "uniform_weights_band_agreement": round(
                sum(a["band"] == b["band"] for a, b in zip(triaged, uniform))
                / len(cases),
                4,
            ),
            "status_blind_band_agreement": round(
                sum(a["band"] == b["band"] for a, b in zip(triaged, status_blind))
                / len(cases),
                4,
            ),
        },
        "leave_one_source_out": leave_one_source_out_triage(cases, weights),
        "limitations": [
            "0/390 natural-conflict cases are labelled, so no triage accuracy is claimed; bands order adjudication, they do not replace it.",
            "Benign-variant candidates are heuristic triage features (taxonomy pairs, normalised titles, one-year deltas), not both_acceptable labels.",
            "Source weights are shrunk disagreement-exposure posteriors, not error rates; ROR/Wikidata have almost no contested comparison surface.",
            "Support scores assume distinct sources corroborate; sources can share upstream errors, and most natural conflicts have one source per value, so corroborated leaders are rare by construction.",
            "Affiliation ranking uses candidate-name similarity only where candidates are named; unnamed stub candidates score zero similarity.",
            "Downstream QA gold derives from assertion statuses; reliability-aware ranking coverage is not factual accuracy.",
        ],
    }
    if database_path is not None:
        results["empirical_source_profile"] = profile
        results["downstream_qa"] = evaluate_reliability_qa(
            build_questions(database_path), weights
        )
    return results


def run_triage_file(
    cases_path: Path,
    output_path: Path,
    *,
    database_path: Path | None = None,
) -> dict[str, Any]:
    cases = [
        json.loads(line)
        for line in cases_path.open(encoding="utf-8")
        if line.strip()
    ]
    results = run_triage(cases, database_path=database_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return results
