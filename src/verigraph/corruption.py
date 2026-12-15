"""Deterministic controlled-corruption benchmark builder."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SEED = "verigraph-corruption-v1"
CASES_PER_TYPE = 100
TYPES = [
    "duplicate_researcher",
    "false_merge",
    "wrong_affiliation",
    "identifier_error",
    "venue_date_conflict",
    "unsupported_assertion",
]


def _rank(value: str) -> str:
    return hashlib.sha256(f"{SEED}:{value}".encode()).hexdigest()


def split_for(work_id: str) -> str:
    bucket = int(_rank(work_id)[:8], 16) % 100
    if bucket < 60:
        return "train"
    if bucket < 80:
        return "validation"
    return "test"


def _case(
    case_type: str,
    work: dict[str, Any],
    corrupted: dict[str, Any],
    expected: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    case_id = "case:" + _rank(case_type + work["entity_id"])[:24]
    return {
        "case_id": case_id,
        "case_type": case_type,
        "split": split_for(work["entity_id"]),
        "work": work,
        "corrupted_assertion": corrupted,
        "expected_repair": expected,
        "evidence": evidence,
    }


def build_benchmark(database_path: Path, output_dir: Path) -> dict[str, Any]:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    entities = {
        row["entity_id"]: dict(row)
        for row in connection.execute("SELECT * FROM entities")
    }
    assertions = [dict(row) for row in connection.execute("SELECT * FROM assertions")]
    by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assertion in assertions:
        by_subject[assertion["subject_id"]].append(assertion)

    selected_work_ids = sorted(
        {
            assertion["subject_id"]
            for assertion in assertions
            if assertion["predicate"] == "language"
        },
        key=_rank,
    )

    def entity_ref(entity_id: str) -> dict[str, Any]:
        entity = entities[entity_id]
        return {
            "entity_id": entity_id,
            "entity_type": entity["entity_type"],
            "name": entity["canonical_name"],
            "identifiers": json.loads(entity["identifiers_json"]),
        }

    def work_context(work_id: str) -> dict[str, Any]:
        values: dict[str, Any] = {"entity_id": work_id}
        for assertion in by_subject[work_id]:
            if assertion["predicate"] in {"title", "publication_year", "doi"}:
                values.setdefault(assertion["predicate"], assertion["literal_value"])
        values["authors"] = [
            entity_ref(assertion["object_id"])
            for assertion in by_subject[work_id]
            if assertion["predicate"] == "authored_by"
            and assertion["object_id"] in entities
            and entities[assertion["object_id"]]["entity_type"] == "Researcher"
        ][:10]
        values["venues"] = [
            entity_ref(assertion["object_id"])
            for assertion in by_subject[work_id]
            if assertion["predicate"] == "published_in" and assertion["object_id"]
        ][:5]
        return values

    institutions = sorted(
        [
            entity_id
            for entity_id, entity in entities.items()
            if entity["entity_type"] in {"Institution", "Funder"}
            and entity["canonical_name"]
        ],
        key=_rank,
    )
    venues = sorted(
        [
            entity_id
            for entity_id, entity in entities.items()
            if entity["entity_type"] == "Venue" and entity["canonical_name"]
        ],
        key=_rank,
    )
    funders = sorted(
        [
            entity_id
            for entity_id, entity in entities.items()
            if entity["entity_type"] == "Funder" and entity["canonical_name"]
        ],
        key=_rank,
    )

    cases: list[dict[str, Any]] = []
    used: dict[str, set[str]] = defaultdict(set)

    def take(case_type: str, candidates: list[str]) -> str | None:
        for work_id in candidates:
            if work_id not in used[case_type]:
                used[case_type].add(work_id)
                return work_id
        return None

    # Duplicate researcher: alias entity should merge into canonical researcher.
    for work_id in selected_work_ids:
        if len([c for c in cases if c["case_type"] == "duplicate_researcher"]) >= CASES_PER_TYPE:
            break
        authors = work_context(work_id)["authors"]
        if not authors or take("duplicate_researcher", [work_id]) is None:
            continue
        author = authors[0]
        duplicate_id = author["entity_id"] + "#duplicate"
        cases.append(
            _case(
                "duplicate_researcher",
                work_context(work_id),
                {
                    "subject_id": work_id,
                    "predicate": "authored_by",
                    "object_id": duplicate_id,
                    "object_name": author["name"],
                },
                {"action": "merge", "target_id": author["entity_id"]},
                [{"type": "same_name_and_work", "researcher": author}],
            )
        )

    # False merge: two distinct authors collapsed into first author.
    for work_id in selected_work_ids:
        if len([c for c in cases if c["case_type"] == "false_merge"]) >= CASES_PER_TYPE:
            break
        authors = work_context(work_id)["authors"]
        if len(authors) < 2 or take("false_merge", [work_id]) is None:
            continue
        cases.append(
            _case(
                "false_merge",
                work_context(work_id),
                {
                    "subject_id": work_id,
                    "predicate": "authored_by",
                    "object_id": authors[0]["entity_id"],
                    "merged_researcher_ids": [authors[0]["entity_id"], authors[1]["entity_id"]],
                },
                {
                    "action": "split",
                    "target_ids": [authors[0]["entity_id"], authors[1]["entity_id"]],
                },
                [{"type": "distinct_author_records", "researchers": authors[:2]}],
            )
        )

    # Wrong affiliation.
    affiliation_assertions = [
        assertion
        for assertion in assertions
        if assertion["predicate"] == "affiliated_with"
        and json.loads(assertion["evidence_json"]).get("work_id") in selected_work_ids
    ]
    affiliation_assertions.sort(key=lambda item: _rank(item["assertion_id"]))
    for assertion in affiliation_assertions:
        if len([c for c in cases if c["case_type"] == "wrong_affiliation"]) >= CASES_PER_TYPE:
            break
        work_id = json.loads(assertion["evidence_json"])["work_id"]
        if take("wrong_affiliation", [work_id]) is None:
            continue
        wrong_id = next(
            item for item in institutions if item != assertion["object_id"]
        )
        cases.append(
            _case(
                "wrong_affiliation",
                work_context(work_id),
                {
                    "subject_id": assertion["subject_id"],
                    "predicate": "affiliated_with",
                    "object_id": wrong_id,
                    "object_name": entities[wrong_id]["canonical_name"],
                },
                {"action": "replace", "target_id": assertion["object_id"]},
                [
                    {
                        "type": "original_affiliation",
                        "researcher": entity_ref(assertion["subject_id"]),
                        "institution": entity_ref(assertion["object_id"]),
                    }
                ],
            )
        )

    # Identifier error: missing or malformed DOI.
    for index, work_id in enumerate(selected_work_ids):
        if len([c for c in cases if c["case_type"] == "identifier_error"]) >= CASES_PER_TYPE:
            break
        context = work_context(work_id)
        if not context.get("doi") or take("identifier_error", [work_id]) is None:
            continue
        corrupted_value = None if index % 2 == 0 else context["doi"].replace("/", "-")
        cases.append(
            _case(
                "identifier_error",
                context,
                {
                    "subject_id": work_id,
                    "predicate": "doi",
                    "literal_value": corrupted_value,
                },
                {"action": "replace", "target_value": context["doi"]},
                [{"type": "cross_source_doi", "doi": context["doi"]}],
            )
        )

    # Venue/date conflict.
    for index, work_id in enumerate(selected_work_ids):
        if len([c for c in cases if c["case_type"] == "venue_date_conflict"]) >= CASES_PER_TYPE:
            break
        context = work_context(work_id)
        if not context.get("venues") or not context.get("publication_year"):
            continue
        if take("venue_date_conflict", [work_id]) is None:
            continue
        if index % 2 == 0:
            wrong_venue = next(
                item for item in venues if item != context["venues"][0]["entity_id"]
            )
            corrupted = {
                "subject_id": work_id,
                "predicate": "published_in",
                "object_id": wrong_venue,
                "object_name": entities[wrong_venue]["canonical_name"],
            }
            expected = {"action": "replace", "target_id": context["venues"][0]["entity_id"]}
        else:
            corrupted = {
                "subject_id": work_id,
                "predicate": "publication_year",
                "literal_value": str(int(context["publication_year"]) + 2),
            }
            expected = {"action": "replace", "target_value": context["publication_year"]}
        cases.append(
            _case(
                "venue_date_conflict",
                context,
                corrupted,
                expected,
                [{"type": "original_venue_date", "venues": context["venues"], "year": context["publication_year"]}],
            )
        )

    # Unsupported assertion: plausible funder with no source evidence.
    for work_id in selected_work_ids:
        if len([c for c in cases if c["case_type"] == "unsupported_assertion"]) >= CASES_PER_TYPE:
            break
        existing = {
            assertion["object_id"]
            for assertion in by_subject[work_id]
            if assertion["predicate"] == "funded_by"
        }
        wrong_id = next((item for item in funders if item not in existing), None)
        if not wrong_id or take("unsupported_assertion", [work_id]) is None:
            continue
        cases.append(
            _case(
                "unsupported_assertion",
                work_context(work_id),
                {
                    "subject_id": work_id,
                    "predicate": "funded_by",
                    "object_id": wrong_id,
                    "object_name": entities[wrong_id]["canonical_name"],
                    "evidence": [],
                },
                {"action": "reject"},
                [{"type": "no_supporting_source_record"}],
            )
        )

    cases.sort(key=lambda item: (item["case_type"], item["case_id"]))
    output_dir.mkdir(parents=True, exist_ok=True)
    cases_path = output_dir / "cases.jsonl"
    with cases_path.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, sort_keys=True) + "\n")
    manifest = {
        "benchmark": "verigraph-controlled-corruption",
        "version": "0.1.0",
        "seed": SEED,
        "cases": len(cases),
        "cases_per_type": dict(Counter(case["case_type"] for case in cases)),
        "splits": dict(Counter(case["split"] for case in cases)),
        "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "split_policy": "deterministic hash of selected work ID; 60/20/20 train/validation/test",
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
