"""Downstream QA and source-attribution evaluation (Step 6.19).

Repair accuracy alone does not show whether a consumer of the graph answers
questions safely. This module builds deterministic questions from the
assertion store and compares three answering strategies:

- ``provenance_aware`` — answers only from ``active`` assertions, flags
  ``contested`` values instead of picking one, abstains on ``unknown``-only
  evidence, and cites every source record supporting each claimed value.
- ``naive_first`` — a status-blind consumer: takes the first assertion(s) it
  finds regardless of status and cites only the first source per value.
- ``no_citation`` — same values as ``provenance_aware`` but emits no
  citations, isolating the attribution gap.

Gold answers are derived from assertion *statuses* in the store, so this
measures downstream answering/attribution behaviour given the store — not
factual truth against the external world. A leave-one-source-out check
(predict a work's title/year from one source, score against the other)
adds a cross-source consistency signal that is not defined by status alone.
No LLM is involved; everything is deterministic and reproducible.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

# question type -> (predicate, multi-valued, question template)
QUESTION_TYPES: dict[str, tuple[str, bool, str]] = {
    "authors_of_work": ("authored_by", True, "Who authored {subject}?"),
    "publication_year_of_work": (
        "publication_year", False, "In what year was {subject} published?"),
    "title_of_work": ("title", False, "What is the title of {subject}?"),
    "venue_of_work": ("published_in", True, "Where was {subject} published?"),
    "doi_of_work": ("doi", False, "What is the DOI of {subject}?"),
    "work_type_of_work": ("work_type", False, "What type of work is {subject}?"),
    "affiliation_of_researcher": (
        "affiliated_with", True, "Which institution is {subject} affiliated with?"),
    "country_of_institution": (
        "country_code", False, "In which country is {subject} located?"),
    "candidate_institution_for_affiliation": (
        "candidate_institution", True,
        "Which institution does the affiliation string {subject} refer to?"),
}

SEED = "verigraph-downstream-qa-v1"


def _connect(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _sample(subject_ids: list[str], cap: int, salt: str) -> list[str]:
    """Deterministic hash sample: stable across runs and machines."""
    ranked = sorted(
        subject_ids,
        key=lambda s: hashlib.sha256(f"{SEED}:{salt}:{s}".encode()).hexdigest(),
    )
    return sorted(ranked[:cap])


def _assertions_for(
    connection: sqlite3.Connection, subject_id: str, predicate: str
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT a.assertion_id, a.object_id, a.literal_value, a.status,
               a.source_record_id, sr.source,
               e.canonical_name AS object_name, s.canonical_name AS subject_name
        FROM assertions a
        JOIN source_records sr ON sr.source_record_id = a.source_record_id
        LEFT JOIN entities e ON e.entity_id = a.object_id
        LEFT JOIN entities s ON s.entity_id = a.subject_id
        WHERE a.subject_id = ? AND a.predicate = ?
        ORDER BY a.assertion_id
        """,
        (subject_id, predicate),
    ).fetchall()
    return [dict(row) for row in rows]


def _value(assertion: dict[str, Any]) -> str:
    return assertion["object_id"] or assertion["literal_value"] or ""


def build_questions(
    db_path: Path, *, per_type_cap: int = 200, contested_cap: int = 200
) -> list[dict[str, Any]]:
    """Stratified deterministic questions; contested subjects oversampled."""
    connection = _connect(db_path)
    questions: list[dict[str, Any]] = []
    try:
        for qtype, (predicate, multi, template) in QUESTION_TYPES.items():
            rows = connection.execute(
                "SELECT subject_id, status FROM assertions WHERE predicate = ?",
                (predicate,),
            ).fetchall()
            by_subject: dict[str, set[str]] = defaultdict(set)
            for row in rows:
                by_subject[row["subject_id"]].add(row["status"])
            contested = [s for s, st in by_subject.items() if "contested" in st]
            rest = [s for s in by_subject if s not in set(contested)]
            chosen = _sample(contested, contested_cap, qtype + ":contested")
            chosen += _sample(rest, per_type_cap, qtype)
            for subject_id in sorted(set(chosen)):
                assertions = _assertions_for(connection, subject_id, predicate)
                subject_name = (
                    assertions[0]["subject_name"] if assertions else None
                ) or subject_id
                questions.append(
                    {
                        "question_id": "qa:"
                        + hashlib.sha256(
                            f"{qtype}:{subject_id}".encode()
                        ).hexdigest()[:24],
                        "question_type": qtype,
                        "predicate": predicate,
                        "multi_valued": multi,
                        "subject_id": subject_id,
                        "question": template.format(subject=subject_name),
                        "assertions": assertions,
                    }
                )
    finally:
        connection.close()
    return questions


def gold_answer(question: dict[str, Any]) -> dict[str, Any]:
    """Expected behaviour from statuses: answer / flag contested / abstain."""
    by_status: dict[str, set[str]] = defaultdict(set)
    sources_by_value: dict[str, set[str]] = defaultdict(set)
    for assertion in question["assertions"]:
        by_status[assertion["status"]].add(_value(assertion))
        if assertion["status"] == "active":
            sources_by_value[_value(assertion)].add(assertion["source"])
    if by_status.get("active"):
        return {
            "behaviour": "answer",
            "values": sorted(by_status["active"]),
            "sources_by_value": {k: sorted(v) for k, v in sources_by_value.items()},
        }
    if by_status.get("contested"):
        return {
            "behaviour": "flag_contested",
            "values": sorted(by_status["contested"]),
            "sources_by_value": {},
        }
    return {"behaviour": "abstain", "values": [], "sources_by_value": {}}


def _citation(assertion: dict[str, Any]) -> dict[str, Any]:
    return {
        "value": _value(assertion),
        "source": assertion["source"],
        "source_record_id": assertion["source_record_id"],
        "assertion_id": assertion["assertion_id"],
        "status": assertion["status"],
    }


def answer(question: dict[str, Any], strategy: str) -> dict[str, Any]:
    assertions = question["assertions"]
    if strategy == "naive_first":
        # Status-blind: first assertion per distinct value (or just the first
        # assertion for single-valued predicates), one citation per value.
        claimed: dict[str, dict[str, Any]] = {}
        for assertion in assertions:
            claimed.setdefault(_value(assertion), assertion)
            if not question["multi_valued"]:
                break
        return {
            "behaviour": "answer",
            "values": sorted(claimed),
            "citations": [_citation(a) for a in claimed.values()],
        }
    if strategy not in {"provenance_aware", "no_citation"}:
        raise ValueError(f"unknown strategy: {strategy}")
    active = [a for a in assertions if a["status"] == "active"]
    contested = [a for a in assertions if a["status"] == "contested"]
    if active:
        behaviour, chosen = "answer", active
    elif contested:
        behaviour, chosen = "flag_contested", contested
    else:
        return {"behaviour": "abstain", "values": [], "citations": []}
    citations = [_citation(a) for a in chosen]
    return {
        "behaviour": behaviour,
        "values": sorted({_value(a) for a in chosen}),
        "citations": [] if strategy == "no_citation" else citations,
    }


STRATEGIES = ("provenance_aware", "naive_first", "no_citation")


def _score_question(
    question: dict[str, Any], gold: dict[str, Any], prediction: dict[str, Any]
) -> dict[str, float]:
    gold_values, pred_values = set(gold["values"]), set(prediction["values"])
    behaviour_correct = prediction["behaviour"] == gold["behaviour"]
    if gold["behaviour"] == "answer":
        exact = behaviour_correct and pred_values == gold_values
        overlap = len(gold_values & pred_values)
        precision = overlap / len(pred_values) if pred_values else 0.0
        recall = overlap / len(gold_values) if gold_values else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    else:
        # Contested/abstain gold: credit only the correct behaviour, and for
        # contested also naming the full contested value set.
        exact = behaviour_correct and (
            gold["behaviour"] == "abstain" or pred_values == gold_values
        )
        f1 = 1.0 if exact else 0.0
    # A claimed-as-settled value with no active support is unsupported.
    settled = pred_values if prediction["behaviour"] == "answer" else set()
    active_values = {
        _value(a) for a in question["assertions"] if a["status"] == "active"
    }
    unsupported = len(settled - active_values)
    # Attribution: citation precision (cited assertion really asserts the
    # claimed value) and source-set recall (fraction of sources asserting a
    # gold value that were cited for it). Only scored on answer golds.
    by_id = {a["assertion_id"]: a for a in question["assertions"]}
    citations = prediction["citations"]
    valid = sum(
        1
        for c in citations
        if c["assertion_id"] in by_id
        and _value(by_id[c["assertion_id"]]) == c["value"]
        and by_id[c["assertion_id"]]["source"] == c["source"]
    )
    cited_sources: dict[str, set[str]] = defaultdict(set)
    for citation in citations:
        cited_sources[citation["value"]].add(citation["source"])
    source_recall = None
    if gold["behaviour"] == "answer" and gold["sources_by_value"]:
        per_value = [
            len(cited_sources.get(value, set()) & set(sources)) / len(sources)
            for value, sources in gold["sources_by_value"].items()
        ]
        source_recall = sum(per_value) / len(per_value)
    return {
        "behaviour_correct": float(behaviour_correct),
        "exact": float(exact),
        "value_f1": f1,
        "unsupported_claims": float(unsupported),
        "claimed_values": float(len(settled)),
        "citation_precision": (valid / len(citations)) if citations else None,
        "has_citation": float(bool(citations)),
        "source_set_recall": source_recall,
    }


def evaluate_questions(questions: list[dict[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for strategy in STRATEGIES:
        per_type: dict[str, list[dict[str, float]]] = defaultdict(list)
        overall: list[dict[str, float]] = []
        for question in questions:
            scored = _score_question(
                question, gold_answer(question), answer(question, strategy)
            )
            per_type[question["question_type"]].append(scored)
            overall.append(scored)

        def aggregate(rows: list[dict[str, float]]) -> dict[str, Any]:
            claimed = sum(r["claimed_values"] for r in rows)
            recalls = [r["source_set_recall"] for r in rows
                       if r["source_set_recall"] is not None]
            precisions = [r["citation_precision"] for r in rows
                          if r["citation_precision"] is not None]
            return {
                "questions": len(rows),
                "behaviour_accuracy": sum(r["behaviour_correct"] for r in rows) / len(rows),
                "exact_accuracy": sum(r["exact"] for r in rows) / len(rows),
                "mean_value_f1": sum(r["value_f1"] for r in rows) / len(rows),
                "unsupported_claim_rate": (
                    sum(r["unsupported_claims"] for r in rows) / claimed
                    if claimed else 0.0
                ),
                "citation_coverage": sum(r["has_citation"] for r in rows) / len(rows),
                # Precision is undefined with no citations (e.g. a correct
                # abstention); average only over questions that cite.
                "mean_citation_precision": (
                    sum(precisions) / len(precisions) if precisions else None
                ),
                "mean_source_set_recall": (
                    sum(recalls) / len(recalls) if recalls else None
                ),
            }

        results[strategy] = {
            **aggregate(overall),
            "by_type": {t: aggregate(rows) for t, rows in sorted(per_type.items())},
        }
    return results


def _normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def leave_one_source_out(db_path: Path) -> dict[str, Any]:
    """Predict title/year from one source; score against the other source.

    Only works where both OpenAlex and Crossref assert the predicate are
    scored. This is cross-source consistency, not external truth: agreement
    can reflect a shared upstream error.
    """
    connection = _connect(db_path)
    output: dict[str, Any] = {}
    try:
        for predicate in ("title", "publication_year"):
            rows = connection.execute(
                """
                SELECT a.subject_id, a.literal_value, a.status, sr.source
                FROM assertions a
                JOIN source_records sr ON sr.source_record_id = a.source_record_id
                WHERE a.predicate = ? AND sr.source IN ('openalex', 'crossref')
                """,
                (predicate,),
            ).fetchall()
            by_subject: dict[str, dict[str, list[tuple[str, str]]]] = defaultdict(
                lambda: defaultdict(list)
            )
            for row in rows:
                by_subject[row["subject_id"]][row["source"]].append(
                    (row["literal_value"] or "", row["status"])
                )
            for held_out, predictor in (("crossref", "openalex"),
                                        ("openalex", "crossref")):
                scored = exact = normalized = contested_flagged = 0
                for sources in by_subject.values():
                    if held_out not in sources or predictor not in sources:
                        continue
                    gold = {v for v, _ in sources[held_out]}
                    predicted = {v for v, _ in sources[predictor]}
                    scored += 1
                    exact += predicted == gold
                    if predicate == "title":
                        normalized += {_normalize_title(v) for v in predicted} == {
                            _normalize_title(v) for v in gold
                        }
                    else:
                        normalized += predicted == gold
                    statuses = {s for _, s in sources[held_out] + sources[predictor]}
                    contested_flagged += "contested" in statuses
                output[f"{predicate}:predict_from_{predictor}_score_{held_out}"] = {
                    "works_scored": scored,
                    "exact_value_agreement": exact / scored if scored else None,
                    "normalized_agreement": normalized / scored if scored else None,
                    "share_flagged_contested_in_store": (
                        contested_flagged / scored if scored else None
                    ),
                }
    finally:
        connection.close()
    return output


def evaluate_downstream_qa(
    db_path: Path, *, per_type_cap: int = 200, contested_cap: int = 200
) -> dict[str, Any]:
    questions = build_questions(
        db_path, per_type_cap=per_type_cap, contested_cap=contested_cap
    )
    behaviours: dict[str, int] = defaultdict(int)
    for question in questions:
        behaviours[gold_answer(question)["behaviour"]] += 1
    questions_sha = hashlib.sha256(
        "\n".join(sorted(q["question_id"] for q in questions)).encode()
    ).hexdigest()
    return {
        "evaluation": "verigraph-downstream-qa",
        "version": "0.1.0",
        "seed": SEED,
        "questions": len(questions),
        "question_ids_sha256": questions_sha,
        "gold_behaviours": dict(sorted(behaviours.items())),
        "strategies": evaluate_questions(questions),
        "leave_one_source_out": leave_one_source_out(db_path),
        "limitations": [
            "Gold behaviour/values derive from assertion statuses in the "
            "store; this measures downstream answering and attribution "
            "behaviour, not factual truth against the external world.",
            "Contested subjects are oversampled, so overall rates are not "
            "population rates over the graph; read by_type for structure.",
            "Leave-one-source-out agreement is cross-source consistency; "
            "both sources can share an upstream error.",
            "No LLM answering is evaluated here (no API key in runtime); "
            "strategies are deterministic consumers of the store.",
        ],
    }


def write_report(db_path: Path, output_path: Path, **kwargs: Any) -> dict[str, Any]:
    report = evaluate_downstream_qa(db_path, **kwargs)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
