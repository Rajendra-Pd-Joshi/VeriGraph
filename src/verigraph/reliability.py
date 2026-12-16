"""Source-reliability scoring, corroboration, and conflict-aware abstention.

Step 6.27 showed that provenance *presence* is not provenance *truth*:
replacing evidence targets with decoys or corrupted values dropped hybrid
exact repair to 7.8%, with most wrong repairs auto-applied.  This module
adds the missing check.  Before an evidence-backed repair may auto-apply,
the evidence claim is corroborated against independent channels already
present in the case:

- **work context** — does the surrounding work record (authors, venues,
  DOI, year) independently support the claimed target?
- **identifier validity** — is the claimed identifier canonically formed
  (DOI/ORCID/ROR/OpenAlex validation reuses Step 6.24/6.26 validators)?
- **identity consistency** — do name and identifiers agree between the
  evidence entity and the matching work-context entity?
- **corrupted-value endorsement** — does the evidence simply endorse the
  corrupted value it is supposed to repair?  That is a strong red flag:
  genuine repair evidence should disagree with the corrupted assertion.
- **source prior** — a hand-set prior per evidence type.  These priors are
  policy constants, not learned probabilities; the ``prior_only`` ablation
  shows they cannot detect misleading evidence on their own.

Decision bands (score in [0, 1]):

- ``accept`` (>= 0.70): evidence corroborated; normal routing applies
  (high-risk repair types still route to a human).
- ``accept_routed`` (0.50-0.70): evidence is stronger than the conflict
  against it, but a channel disagrees, so a human sees the proposal.
- ``fallback`` (< 0.50): evidence rejected; the independent work-context
  (rule-only) proposal is offered instead, always routed to a human.
- ``abstain`` (< 0.50, no independent proposal): ``no_change`` to a human.
- ``no_evidence``: no provenance at all; the work-context proposal may be
  shown to a human but never auto-applied.

Nothing here reads ``expected_repair``; expected repairs are used only by
the evaluation harness for scoring.  Scores are transparent policy scores,
not calibrated probabilities, and all benchmark numbers remain synthetic.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from verigraph.ablations import _rows_for_method, _summarise, stress_cases
from verigraph.entity_resolution import normalize_name, validate_identifier
from verigraph.evaluation import _exact, hybrid, rule_only

Proposal = dict[str, Any]

# Hand-set policy priors per evidence type (not learned).  Unknown or
# unverified evidence starts low so it must earn trust via corroboration.
SOURCE_PRIORS: dict[str, float] = {
    "cross_source_doi": 0.90,
    "same_name_and_work": 0.85,
    "distinct_author_records": 0.85,
    "original_venue_date": 0.85,
    "original_affiliation": 0.85,
    "no_supporting_source_record": 0.80,
    "supporting_source_record": 0.25,
    "unverified_claim": 0.20,
}
DEFAULT_PRIOR = 0.40

WEIGHTS = {"prior": 0.35, "work": 0.35, "validity": 0.15, "identity": 0.15}
ENDORSEMENT_PENALTY = 0.35
ACCEPT_THRESHOLD = 0.70
ROUTED_THRESHOLD = 0.50

SCENARIOS = (
    "clean",
    "ambiguous_context",
    "evidence_dropout",
    "misleading_evidence",
    "combined_ambiguous_misleading",
)


def source_reliability(
    agreements: int,
    disagreements: int,
    *,
    prior_alpha: float = 2.0,
    prior_beta: float = 2.0,
) -> dict[str, Any]:
    """Beta-smoothed agreement reliability with a Wilson lower bound.

    ``agreements``/``disagreements`` are counts of observations where a
    source agreed or disagreed with independent corroboration.  The
    posterior mean shrinks small samples toward 0.5; the Wilson bound is
    the conservative figure to quote for thin evidence.  Agreement is not
    truth: two sources can agree and both be wrong, and a contested
    assertion may be contested because the *other* source is wrong.
    """

    if agreements < 0 or disagreements < 0:
        raise ValueError("counts must be non-negative")
    total = agreements + disagreements
    posterior = (agreements + prior_alpha) / (total + prior_alpha + prior_beta)
    if total == 0:
        wilson_lower = 0.0
    else:
        z = 1.96
        p = agreements / total
        denom = 1 + z * z / total
        centre = (p + z * z / (2 * total)) / denom
        margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / denom
        wilson_lower = max(0.0, centre - margin)
    return {
        "agreements": agreements,
        "disagreements": disagreements,
        "observations": total,
        "posterior_mean": posterior,
        "wilson_lower_95": wilson_lower,
    }


def _entity_id_valid(entity_id: str | None) -> float:
    """+1 canonical identifier, -1 malformed/non-canonical, 0 unknown form."""

    if not entity_id:
        return -1.0
    if "#" in entity_id:
        # A fragment suffix is never part of a canonical entity identifier
        # in this store (cf. constraint C9); it marks a derived/decoy id.
        return -1.0
    for prefix, kind in (
        ("https://openalex.org/", "openalex"),
        ("https://ror.org/", "ror"),
        ("https://www.wikidata.org/", "wikidata"),
    ):
        if entity_id.startswith(prefix):
            _, issues = validate_identifier(kind, entity_id)
            return -1.0 if issues else 1.0
    return 0.0


def _orcid_valid(entity: dict[str, Any]) -> float | None:
    orcid = (entity.get("identifiers") or {}).get("orcid")
    if not orcid:
        return None
    _, issues = validate_identifier("orcid", orcid)
    return -1.0 if issues else 1.0


def _mean_signal(values: list[float | None]) -> float:
    """Weakest-link validity: one invalid identifier contaminates the claim."""
    present = [value for value in values if value is not None]
    return min(present) if present else 0.0


def corroborate(case: dict[str, Any]) -> dict[str, Any]:
    """Score the case's evidence claim against independent channels.

    Returns signals in [-1, 1] (0 = channel absent/neutral), the weighted
    score in [0, 1], the decision band, and human-readable reasons.  The
    expected repair is never consulted.
    """

    evidence = case.get("evidence") or []
    corrupted = case["corrupted_assertion"]
    work = case["work"]
    case_type = case["case_type"]
    reasons: list[str] = []
    if not evidence:
        return {
            "decision": "no_evidence",
            "score": 0.0,
            "signals": {},
            "reasons": ["no provenance evidence present"],
        }
    first = evidence[0]
    prior = SOURCE_PRIORS.get(first.get("type", ""), DEFAULT_PRIOR)
    work_signal = 0.0
    validity_signal = 0.0
    identity_signal = 0.0
    endorses_corrupted = False

    authors = work.get("authors") or []
    author_by_id = {author["entity_id"]: author for author in authors}
    venues = work.get("venues") or []

    if case_type == "duplicate_researcher":
        researcher = first.get("researcher") or {}
        target = researcher.get("entity_id")
        validity_signal = _mean_signal(
            [_entity_id_valid(target), _orcid_valid(researcher)]
        )
        if target in author_by_id:
            work_signal = 1.0
            reasons.append("evidence researcher is a work author")
            match = author_by_id[target]
            identity_signal = (
                1.0
                if normalize_name(match.get("name"))
                == normalize_name(researcher.get("name"))
                else -1.0
            )
        else:
            work_signal = -1.0
            reasons.append("evidence researcher is not among work authors")
            same_name = [
                author
                for author in authors
                if normalize_name(author.get("name"))
                == normalize_name(researcher.get("name"))
            ]
            identity_signal = -1.0 if same_name else 0.0
            if same_name:
                reasons.append("same-name work author has a different identifier")
        endorses_corrupted = target == corrupted.get("object_id")
    elif case_type == "false_merge":
        researchers = first.get("researchers") or []
        targets = [item.get("entity_id") for item in researchers]
        validity_signal = _mean_signal(
            [_entity_id_valid(target) for target in targets]
            + [_orcid_valid(item) for item in researchers]
        )
        if targets and all(target in author_by_id for target in targets):
            work_signal = 1.0
            reasons.append("all evidence researchers are work authors")
            identity_signal = (
                1.0
                if all(
                    normalize_name(author_by_id[item["entity_id"]].get("name"))
                    == normalize_name(item.get("name"))
                    for item in researchers
                )
                else -1.0
            )
        else:
            # Set claims are all-or-nothing: one uncorroborated member
            # contaminates the whole split target set.
            work_signal = -1.0
            reasons.append("split target set is not fully corroborated by authors")
            identity_signal = -1.0 if targets else 0.0
        endorses_corrupted = targets == [corrupted.get("object_id")]
    elif case_type == "identifier_error":
        claimed = first.get("doi")
        if claimed:
            _, issues = validate_identifier("doi", claimed)
            validity_signal = -1.0 if issues else 1.0
            if issues:
                reasons.append(f"claimed DOI is not canonical: {issues}")
        else:
            validity_signal = -1.0
        if claimed and claimed == work.get("doi"):
            work_signal = 1.0
            reasons.append("claimed DOI matches work DOI")
        elif claimed:
            work_signal = -1.0
            reasons.append("claimed DOI disagrees with work DOI")
        endorses_corrupted = bool(claimed) and claimed == corrupted.get(
            "literal_value"
        )
    elif case_type == "venue_date_conflict":
        if corrupted.get("predicate") == "published_in":
            claimed_venues = first.get("venues") or []
            target = claimed_venues[0].get("entity_id") if claimed_venues else None
            validity_signal = _entity_id_valid(target)
            venue_by_id = {venue["entity_id"]: venue for venue in venues}
            if target in venue_by_id:
                work_signal = 1.0
                reasons.append("evidence venue is a work venue")
                identity_signal = (
                    1.0
                    if normalize_name(venue_by_id[target].get("name"))
                    == normalize_name(claimed_venues[0].get("name"))
                    else -1.0
                )
            else:
                work_signal = -1.0
                reasons.append("evidence venue is not among work venues")
            endorses_corrupted = target == corrupted.get("object_id")
        else:
            claimed_year = first.get("year")
            validity_signal = (
                1.0
                if claimed_year and re.fullmatch(r"(19|20)\d{2}", str(claimed_year))
                else -1.0
            )
            if claimed_year and str(claimed_year) == str(work.get("publication_year")):
                work_signal = 1.0
                reasons.append("claimed year matches work year")
            elif claimed_year:
                work_signal = -1.0
                reasons.append("claimed year disagrees with work year")
            endorses_corrupted = bool(claimed_year) and str(claimed_year) == str(
                corrupted.get("literal_value")
            )
    elif case_type == "wrong_affiliation":
        institution = first.get("institution") or {}
        target = institution.get("entity_id")
        validity_signal = _entity_id_valid(target)
        # The case carries no independent institution channel, so work
        # corroboration stays neutral; researcher identity is checkable.
        researcher = first.get("researcher") or {}
        if researcher.get("entity_id") in author_by_id:
            identity_signal = 1.0
            reasons.append("evidence researcher is a work author")
        elif researcher:
            identity_signal = -1.0
            reasons.append("evidence researcher is not among work authors")
        endorses_corrupted = target == corrupted.get("object_id")
    elif case_type == "unsupported_assertion":
        if first.get("type") == "no_supporting_source_record":
            if not corrupted.get("evidence"):
                work_signal = 1.0
                reasons.append("assertion carries no supporting evidence")
            else:
                # An unverified claim attached to the assertion is a weak
                # contradiction of the absence claim, not corroboration.
                work_signal = -0.5
                reasons.append("assertion carries an unverified supporting claim")
        else:
            work_signal = -0.5
            reasons.append("evidence does not establish absence of support")
    else:
        reasons.append(f"no corroboration rules for case type {case_type}")

    if endorses_corrupted:
        reasons.append("evidence endorses the corrupted value")
    claim_present = {
        "duplicate_researcher": bool((first.get("researcher") or {}).get("entity_id")),
        "false_merge": bool(first.get("researchers")),
        "identifier_error": bool(first.get("doi")),
        "venue_date_conflict": bool(first.get("venues") or first.get("year")),
        "wrong_affiliation": bool((first.get("institution") or {}).get("entity_id")),
        "unsupported_assertion": bool(first.get("type")),
    }.get(case_type, True)
    if not claim_present:
        reasons.append("evidence carries no usable claim")
    signals = {
        "prior": prior,
        "work": work_signal,
        "validity": validity_signal,
        "identity": identity_signal,
        "endorses_corrupted": endorses_corrupted,
    }
    score = (
        WEIGHTS["prior"] * prior
        + WEIGHTS["work"] * (work_signal + 1) / 2
        + WEIGHTS["validity"] * (validity_signal + 1) / 2
        + WEIGHTS["identity"] * (identity_signal + 1) / 2
        - (ENDORSEMENT_PENALTY if endorses_corrupted else 0.0)
    )
    score = min(1.0, max(0.0, score))
    if validity_signal == -1.0:
        # Hard gate (cf. constraint C9): a non-canonical or malformed
        # claimed identifier may be shown to a human, never auto-applied,
        # even when every other channel was fabricated consistently.
        score = min(score, ACCEPT_THRESHOLD - 0.01)
        reasons.append("non-canonical claimed identifier caps auto-acceptance")
    if not claim_present:
        score = min(score, ROUTED_THRESHOLD - 0.01)
    if score >= ACCEPT_THRESHOLD:
        decision = "accept"
    elif score >= ROUTED_THRESHOLD:
        decision = "accept_routed"
    else:
        decision = "conflict"
    return {
        "decision": decision,
        "score": score,
        "signals": signals,
        "reasons": reasons,
        "claim_present": claim_present,
    }


def reliability_aware(
    case: dict[str, Any],
    *,
    fallback: bool = True,
    use_endorsement: bool = True,
    prior_only: bool = False,
) -> Proposal:
    """Evidence-backed repair gated by corroboration, with safe fallback.

    Ablation switches: ``fallback=False`` abstains instead of offering the
    independent work-context proposal; ``use_endorsement=False`` drops the
    corrupted-value endorsement penalty; ``prior_only=True`` trusts the
    source prior without any corroboration channel.
    """

    assessment = corroborate(case)
    decision = assessment["decision"]
    score = assessment["score"]
    if prior_only and decision != "no_evidence":
        score = assessment["signals"]["prior"]
        decision = (
            "accept"
            if score >= ACCEPT_THRESHOLD
            else "accept_routed"
            if score >= ROUTED_THRESHOLD
            else "conflict"
        )
    elif not use_endorsement and assessment["signals"].get("endorses_corrupted"):
        score = min(1.0, score + ENDORSEMENT_PENALTY)
        decision = (
            "accept"
            if score >= ACCEPT_THRESHOLD
            else "accept_routed"
            if score >= ROUTED_THRESHOLD
            else "conflict"
        )

    if decision == "no_evidence":
        proposal = dict(rule_only(case))
        if proposal["action"] == "no_change":
            return {
                "action": "no_change",
                "route": "human",
                "confidence": 0.3,
                "reliability_decision": "abstain_no_evidence",
                "reliability_score": 0.0,
            }
        # Without provenance a repair may be shown to a human, never
        # auto-applied (contrast Step 6.27 dropout: total abstention).
        proposal["route"] = "human"
        proposal["confidence"] = min(float(proposal["confidence"]), 0.6)
        proposal["reliability_decision"] = "no_evidence_routed"
        proposal["reliability_score"] = 0.0
        return proposal

    if decision in {"accept", "accept_routed"}:
        proposal = dict(hybrid(case))
        if decision == "accept_routed":
            proposal["route"] = "human"
        proposal["confidence"] = round(score, 4)
        proposal["reliability_decision"] = decision
        proposal["reliability_score"] = round(score, 4)
        return proposal

    # Conflict: evidence is not trustworthy enough to act on.
    if fallback:
        proposal = dict(rule_only(case))
        evidence_proposal = hybrid(case)
        same_as_evidence = assessment.get("claim_present", True) and (
            proposal["action"] == evidence_proposal["action"]
        ) and all(
            proposal.get(key) == evidence_proposal.get(key)
            for key in ("target_id", "target_ids", "target_value")
        )
        if proposal["action"] != "no_change" and not same_as_evidence:
            proposal["route"] = "human"
            proposal["confidence"] = 0.55
            proposal["reliability_decision"] = "fallback"
            proposal["reliability_score"] = round(score, 4)
            return proposal
    return {
        "action": "no_change",
        "route": "human",
        "confidence": 0.3,
        "reliability_decision": "abstain_conflict",
        "reliability_score": round(score, 4),
    }


METHODS: dict[str, Callable[[dict[str, Any]], Proposal]] = {
    "rule_only": lambda case: dict(rule_only(case)),
    "full_hybrid": lambda case: dict(hybrid(case)),
    "reliability_aware": reliability_aware,
    "reliability_no_fallback": lambda case: reliability_aware(case, fallback=False),
    "reliability_no_endorsement_check": lambda case: reliability_aware(
        case, use_endorsement=False
    ),
    "reliability_prior_only": lambda case: reliability_aware(case, prior_only=True),
}


def scenario_cases(cases: list[dict[str, Any]], scenario: str) -> list[dict[str, Any]]:
    if scenario == "clean":
        return stress_cases(cases, "clean")
    if scenario == "combined_ambiguous_misleading":
        # Both channels corrupted at once: the honest limit case.  The
        # system should stop auto-applying even if exact repair collapses.
        return stress_cases(
            stress_cases(cases, "ambiguous_context"), "misleading_evidence"
        )
    if scenario in SCENARIOS:
        return stress_cases(cases, scenario)
    raise ValueError(f"unknown scenario: {scenario}")


def _decision_diagnostics(cases: list[dict[str, Any]]) -> dict[str, Any]:
    decisions: Counter[str] = Counter()
    scores: list[float] = []
    by_type: dict[str, dict[str, Any]] = {}
    for case in cases:
        proposal = reliability_aware(case)
        decisions[proposal["reliability_decision"]] += 1
        scores.append(float(proposal["reliability_score"]))
        bucket = by_type.setdefault(
            case["case_type"], {"cases": 0, "decisions": Counter(), "exact": 0}
        )
        bucket["cases"] += 1
        bucket["decisions"][proposal["reliability_decision"]] += 1
        bucket["exact"] += int(_exact(proposal, case["expected_repair"]))
    return {
        "decisions": dict(sorted(decisions.items())),
        "mean_reliability_score": sum(scores) / len(scores) if scores else None,
        "by_type": {
            case_type: {
                "cases": bucket["cases"],
                "decisions": dict(sorted(bucket["decisions"].items())),
                "exact_accuracy": bucket["exact"] / bucket["cases"],
            }
            for case_type, bucket in sorted(by_type.items())
        },
    }


def empirical_source_profile(database_path: Path) -> dict[str, Any]:
    """Per-source assertion-status profile from the real graph (read-only).

    Active vs contested counts feed :func:`source_reliability` as
    agreement/disagreement exposure.  This is *disagreement exposure*, not
    a source error rate: contested assertions are contested because sources
    disagree, and either side may be wrong; ``unknown`` assertions are
    reported separately and excluded from the reliability counts.
    """

    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT sr.source, a.status, COUNT(*) FROM assertions a "
            "JOIN source_records sr ON sr.source_record_id = a.source_record_id "
            "GROUP BY sr.source, a.status ORDER BY sr.source, a.status"
        ).fetchall()
    finally:
        connection.close()
    profile: dict[str, Any] = {}
    for source, status, count in rows:
        profile.setdefault(source, {})[status] = count
    for source, counts in profile.items():
        counts["total"] = sum(counts.values())
        counts["reliability"] = source_reliability(
            counts.get("active", 0), counts.get("contested", 0)
        )
    return profile


def run_reliability(
    cases: list[dict[str, Any]], *, database_path: Path | None = None
) -> dict[str, Any]:
    if not cases:
        raise ValueError("cases must be non-empty")
    results: dict[str, Any] = {
        "benchmark_version": "0.1.0",
        "cases": len(cases),
        "policy": {
            "source_priors": SOURCE_PRIORS,
            "default_prior": DEFAULT_PRIOR,
            "weights": WEIGHTS,
            "endorsement_penalty": ENDORSEMENT_PENALTY,
            "accept_threshold": ACCEPT_THRESHOLD,
            "routed_threshold": ROUTED_THRESHOLD,
        },
        "scenarios": {},
        "limitations": [
            "Controlled corruptions and stress transforms are synthetic; exact figures are not real-world accuracy.",
            "Source priors and signal weights are hand-set policy constants, not learned or calibrated probabilities.",
            "Corroboration channels are the channels present in benchmark cases (work context, identifier validity, identity, corrupted-value endorsement); a source that fabricates mutually consistent evidence across all channels would still pass.",
            "Fallback proposals are always human-routed; exact accuracy counts the proposal, while auto-apply harmful rate measures what would be applied without review.",
            "Empirical source profile measures disagreement exposure (active vs contested), not per-source error rates; unknown-status assertions are excluded from reliability counts.",
            "Natural-conflict cases remain unlabelled, so no reliability accuracy is claimed there.",
        ],
    }
    for scenario in SCENARIOS:
        transformed = scenario_cases(cases, scenario)
        results["scenarios"][scenario] = {
            "methods": {
                name: _summarise(_rows_for_method(transformed, method))
                for name, method in METHODS.items()
            },
            "reliability_diagnostics": _decision_diagnostics(transformed),
        }
    if database_path is not None:
        results["empirical_source_profile"] = empirical_source_profile(database_path)
    return results


def run_reliability_file(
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
    results = run_reliability(cases, database_path=database_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return results
