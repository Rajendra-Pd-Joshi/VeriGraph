"""Constraint engine and ranked violation queue.

C1--C8 are the Phase A constraints. C9 (Step 6.26) adds identifier
canonicalisation: identifiers must be stored in canonical form, and
distinct raw spellings must not collide on one canonical identifier --
the failure mode behind the duplicate Work entities found by the RDF
export (Step 6.18) and audited in Step 6.24. C9 is a review signal
only: it proposes the canonical form in the violation explanation and
never rewrites a stored identifier or merges entities.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from verigraph.entity_resolution import STRONG_KINDS, validate_identifier

CONSTRAINTS = [
    ("C1", "identifier_format", "high", "DOI and ROR identifiers must be well formed."),
    ("C2", "single_valued_conflict", "high", "Single-valued work fields must not conflict."),
    ("C3", "selected_work_completeness", "medium", "Selected works need title, year, author and venue."),
    ("C4", "relationship_type", "high", "Relationship targets must have compatible entity types."),
    ("C5", "citation_temporal_order", "medium", "A work must not cite a later-dated work."),
    ("C6", "provenance_required", "critical", "Every assertion needs source and activity provenance."),
    ("C7", "affiliation_resolution", "medium", "Affiliation strings need one confident chosen institution."),
    ("C8", "inactive_institution_affiliation", "low", "Affiliations should not point to inactive ROR records."),
    ("C9", "identifier_canonicalisation", "high", "Identifiers must be stored in canonical form; distinct raw spellings must not collide on one canonical identifier."),
]
SEVERITY_WEIGHT = {"critical": 100, "high": 80, "medium": 50, "low": 20}
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
ROR_RE = re.compile(r"^https://ror\.org/0[a-z0-9]{8}$")
EXPECTED_TYPES = {
    "authored_by": "Researcher",
    "affiliated_with": {"Institution", "Funder"},
    "published_in": "Venue",
    "has_topic": "Topic",
    "funded_by": {"Funder", "Institution"},
    "cites": "Work",
    "candidate_institution": {"Institution", "Funder"},
}


def _violation_id(
    constraint_id: str,
    subject_id: str,
    assertion_ids: list[str],
    discriminator: str = "",
) -> str:
    # The discriminator keeps ids unique when one subject can raise
    # several violations of the same constraint (C9: one per identifier
    # value). It defaults to empty so C1--C8 ids are unchanged.
    parts: list[Any] = [constraint_id, subject_id, sorted(assertion_ids)]
    if discriminator:
        parts.append(discriminator)
    payload = json.dumps(parts)
    return "violation:" + hashlib.sha256(payload.encode()).hexdigest()[:32]


def run_constraints(database_path: Path) -> dict[str, Any]:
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

    violations: list[dict[str, Any]] = []

    def add(
        constraint_id: str,
        subject_id: str,
        assertion_ids: list[str],
        explanation: str,
        confidence: float = 1.0,
        discriminator: str = "",
    ) -> None:
        severity = next(item[2] for item in CONSTRAINTS if item[0] == constraint_id)
        violations.append(
            {
                "violation_id": _violation_id(
                    constraint_id, subject_id, assertion_ids, discriminator
                ),
                "constraint_id": constraint_id,
                "severity": severity,
                "subject_id": subject_id,
                "assertion_ids": assertion_ids,
                "explanation": explanation,
                "score": SEVERITY_WEIGHT[severity] + confidence,
            }
        )

    # C1 identifier formats.
    for assertion in assertions:
        if assertion["predicate"] == "doi" and not DOI_RE.match(
            assertion["literal_value"] or ""
        ):
            add("C1", assertion["subject_id"], [assertion["assertion_id"]],
                f"Malformed DOI: {assertion['literal_value']}")
    for entity_id, entity in entities.items():
        identifiers = json.loads(entity["identifiers_json"])
        ror = identifiers.get("ror")
        if ror and not ROR_RE.match(ror):
            add("C1", entity_id, [], f"Malformed ROR ID: {ror}")

    # C2 contested single-valued fields, grouped by subject/predicate.
    contested: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for assertion in assertions:
        if assertion["status"] == "contested":
            contested[(assertion["subject_id"], assertion["predicate"])].append(assertion)
    for (subject_id, predicate), group in contested.items():
        values = sorted({item["literal_value"] for item in group})
        add("C2", subject_id, [item["assertion_id"] for item in group],
            f"Conflicting {predicate} values: {values}")

    # C3 completeness for selected works, identified by OpenAlex language assertion.
    selected_works = {
        assertion["subject_id"]
        for assertion in assertions
        if assertion["predicate"] == "language"
    }
    for work_id in selected_works:
        predicates = {item["predicate"] for item in by_subject[work_id]}
        missing = [
            predicate
            for predicate in ("title", "publication_year", "authored_by", "published_in")
            if predicate not in predicates
        ]
        if missing:
            add("C3", work_id, [], f"Selected work is missing: {', '.join(missing)}")

    # C4 relationship target types.
    for assertion in assertions:
        expected = EXPECTED_TYPES.get(assertion["predicate"])
        if expected and assertion["object_id"]:
            expected_types = {expected} if isinstance(expected, str) else expected
            actual = entities.get(assertion["object_id"], {}).get("entity_type")
            if actual not in expected_types:
                add("C4", assertion["subject_id"], [assertion["assertion_id"]],
                    f"{assertion['predicate']} targets {actual}, expected {sorted(expected_types)}")

    # C5 citation temporal order where both years are known.
    years: dict[str, set[int]] = defaultdict(set)
    for assertion in assertions:
        if assertion["predicate"] == "publication_year" and assertion["literal_value"]:
            try:
                years[assertion["subject_id"]].add(int(assertion["literal_value"]))
            except ValueError:
                pass
    for assertion in assertions:
        if assertion["predicate"] != "cites" or not assertion["object_id"]:
            continue
        subject_years = years.get(assertion["subject_id"], set())
        object_years = years.get(assertion["object_id"], set())
        if subject_years and object_years and max(subject_years) < min(object_years):
            add("C5", assertion["subject_id"], [assertion["assertion_id"]],
                f"Cites work dated {min(object_years)} from {max(subject_years)}")

    # C6 provenance.
    for assertion in assertions:
        if not assertion["source_record_id"] or not assertion["activity_id"]:
            add("C6", assertion["subject_id"], [assertion["assertion_id"]],
                "Assertion lacks source or activity provenance")

    # C7 affiliation resolution.
    for entity_id, entity in entities.items():
        if entity["entity_type"] != "AffiliationString":
            continue
        candidates = [
            item for item in by_subject[entity_id]
            if item["predicate"] == "candidate_institution"
        ]
        chosen = [
            item for item in candidates
            if json.loads(item["evidence_json"]).get("chosen")
        ]
        if not candidates:
            add("C7", entity_id, [], "Affiliation string has no ROR candidate", 0.9)
        elif not chosen:
            add("C7", entity_id, [item["assertion_id"] for item in candidates],
                f"Affiliation string has {len(candidates)} candidates but none chosen", 0.8)
        elif len(chosen) > 1:
            add("C7", entity_id, [item["assertion_id"] for item in chosen],
                "Affiliation string has multiple chosen candidates", 0.7)

    # C8 inactive institution affiliations.
    inactive = {
        assertion["subject_id"]
        for assertion in assertions
        if assertion["predicate"] == "status" and assertion["literal_value"] == "inactive"
    }
    for assertion in assertions:
        if assertion["predicate"] == "affiliated_with" and assertion["object_id"] in inactive:
            add("C8", assertion["subject_id"], [assertion["assertion_id"]],
                "Affiliation points to an inactive ROR institution", 0.6)

    # C9 identifier canonicalisation (Step 6.26). Every stored strong
    # identifier is validated against its canonical form (the Step 6.24
    # validators, incl. ORCID/ISSN checksums); non-canonical, malformed
    # or bad-checksum values raise one violation each, proposing the
    # canonical form. Distinct raw spellings that canonicalise to the
    # same identifier raise a collision violation: that is how one real
    # work became two entities via a Unicode-hyphen DOI. Identical raw
    # values shared by several entities are *not* C9 -- that is the
    # entity-resolution merge-proposal territory of Step 6.24.
    c9_values: Counter = Counter()
    c9_issues: Counter = Counter()
    c9_examples: list[dict[str, Any]] = []
    canonical_forms: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )  # (kind, canonical) -> raw spelling -> entity ids
    for entity_id, entity in entities.items():
        identifiers = json.loads(entity["identifiers_json"])
        for kind in STRONG_KINDS:
            raw_values = identifiers.get(kind)
            if raw_values is None:
                continue
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            for raw in sorted({str(value) for value in raw_values}):
                canonical, issues = validate_identifier(kind, raw)
                c9_values[kind] += 1
                if "malformed" not in issues and "invalid_checksum" not in issues:
                    canonical_forms[(kind, canonical)][raw].add(entity_id)
                if not issues:
                    continue
                for issue in issues:
                    c9_issues[issue] += 1
                confidence = (
                    1.0
                    if {"malformed", "invalid_checksum"} & set(issues)
                    else 0.95
                    if "unicode_dash" in issues
                    else 0.9
                )
                add(
                    "C9",
                    entity_id,
                    [],
                    f"Non-canonical {kind} identifier {raw!r} "
                    f"({', '.join(issues)}); canonical form: {canonical}",
                    confidence,
                    discriminator=f"{kind}:{raw}",
                )
                if len(c9_examples) < 10:
                    c9_examples.append(
                        {
                            "entity_id": entity_id,
                            "kind": kind,
                            "raw": raw,
                            "canonical": canonical,
                            "issues": issues,
                        }
                    )
    c9_collisions: list[dict[str, Any]] = []
    for (kind, canonical), spellings in sorted(canonical_forms.items()):
        if len(spellings) < 2:
            continue
        entity_ids = sorted(
            {entity_id for ids in spellings.values() for entity_id in ids}
        )
        c9_collisions.append(
            {
                "kind": kind,
                "canonical": canonical,
                "raw_spellings": sorted(spellings),
                "entity_ids": entity_ids,
            }
        )
        add(
            "C9",
            entity_ids[0],
            [],
            f"Identifier collision: {len(spellings)} raw {kind} spellings "
            f"{sorted(spellings)} canonicalise to {canonical} across "
            f"{len(entity_ids)} entities {entity_ids}",
            0.95,
            discriminator=f"collision:{kind}:{canonical}",
        )

    violations.sort(key=lambda item: (-item["score"], item["violation_id"]))
    with connection:
        connection.execute("DROP TABLE IF EXISTS violations")
        connection.execute("DROP TABLE IF EXISTS constraints")
        connection.execute(
            "CREATE TABLE constraints (constraint_id TEXT PRIMARY KEY, name TEXT, severity TEXT, description TEXT)"
        )
        connection.execute(
            """CREATE TABLE violations (
                violation_id TEXT PRIMARY KEY,
                constraint_id TEXT NOT NULL,
                severity TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                assertion_ids_json TEXT NOT NULL,
                explanation TEXT NOT NULL,
                score REAL NOT NULL,
                rank INTEGER NOT NULL
            )"""
        )
        connection.executemany("INSERT INTO constraints VALUES (?, ?, ?, ?)", CONSTRAINTS)
        connection.executemany(
            "INSERT INTO violations VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    item["violation_id"],
                    item["constraint_id"],
                    item["severity"],
                    item["subject_id"],
                    json.dumps(item["assertion_ids"]),
                    item["explanation"],
                    item["score"],
                    rank,
                )
                for rank, item in enumerate(violations, start=1)
            ],
        )

    by_constraint = Counter(item["constraint_id"] for item in violations)
    by_severity = Counter(item["severity"] for item in violations)
    return {
        "constraints": len(CONSTRAINTS),
        "violations": len(violations),
        "by_constraint": dict(sorted(by_constraint.items())),
        "by_severity": dict(by_severity),
        "top_violations": violations[:10],
        "identifier_canonicalisation": {
            "values_checked_by_kind": dict(sorted(c9_values.items())),
            "values_checked": sum(c9_values.values()),
            "issues": dict(sorted(c9_issues.items())),
            "collision_groups": len(c9_collisions),
            "collisions": c9_collisions,
            "examples": c9_examples,
        },
    }
