"""Canonical entity, assertion and provenance store for graph version 0.

SQLite is the local Phase A system of record. The schema uses portable types
and JSON text so it can be migrated to PostgreSQL for deployment.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE graph_versions (
    version INTEGER PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    description TEXT NOT NULL
);
CREATE TABLE provenance_activities (
    activity_id TEXT PRIMARY KEY,
    activity_type TEXT NOT NULL,
    agent TEXT NOT NULL,
    started_at TEXT NOT NULL,
    details_json TEXT NOT NULL
);
CREATE TABLE source_records (
    source_record_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    retrieved_at TEXT,
    activity_id TEXT NOT NULL REFERENCES provenance_activities(activity_id),
    payload_sha256 TEXT NOT NULL
);
CREATE TABLE entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    canonical_name TEXT,
    identifiers_json TEXT NOT NULL,
    first_seen_version INTEGER NOT NULL
);
CREATE TABLE assertions (
    assertion_id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES entities(entity_id),
    predicate TEXT NOT NULL,
    object_id TEXT REFERENCES entities(entity_id),
    literal_value TEXT,
    status TEXT NOT NULL,
    confidence REAL,
    source_record_id TEXT NOT NULL REFERENCES source_records(source_record_id),
    activity_id TEXT NOT NULL REFERENCES provenance_activities(activity_id),
    graph_version INTEGER NOT NULL,
    evidence_json TEXT NOT NULL,
    CHECK ((object_id IS NULL) != (literal_value IS NULL))
);
CREATE INDEX assertions_subject_idx ON assertions(subject_id, predicate);
CREATE INDEX assertions_object_idx ON assertions(object_id, predicate);
CREATE INDEX assertions_status_idx ON assertions(status);
"""


def _hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:100]


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    return value.strip().lower().removeprefix("https://doi.org/").removeprefix("doi:")


class GraphStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        self.connection = sqlite3.connect(path)
        self.connection.executescript(SCHEMA)
        self.entities: dict[str, tuple[str, str | None, dict[str, Any]]] = {}
        self.assertions: dict[str, tuple[Any, ...]] = {}

    def add_entity(
        self,
        entity_id: str,
        entity_type: str,
        canonical_name: str | None,
        identifiers: dict[str, Any] | None = None,
    ) -> str:
        identifiers = {k: v for k, v in (identifiers or {}).items() if v}
        if entity_id in self.entities:
            old_type, old_name, old_ids = self.entities[entity_id]
            merged = {**old_ids, **identifiers}
            self.entities[entity_id] = (old_type, old_name or canonical_name, merged)
        else:
            self.entities[entity_id] = (entity_type, canonical_name, identifiers)
        return entity_id

    def add_assertion(
        self,
        *,
        subject_id: str,
        predicate: str,
        object_id: str | None = None,
        literal_value: Any = None,
        status: str = "active",
        confidence: float | None = None,
        source_record_id: str,
        activity_id: str,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        literal = None if literal_value is None else str(literal_value)
        assertion_id = "assertion:" + _hash(
            [subject_id, predicate, object_id, literal, source_record_id]
        )[:32]
        self.assertions[assertion_id] = (
            assertion_id,
            subject_id,
            predicate,
            object_id,
            literal,
            status,
            confidence,
            source_record_id,
            activity_id,
            0,
            json.dumps(evidence or {}, sort_keys=True),
        )

    def finish(
        self,
        *,
        snapshot_id: str,
        activities: list[tuple[str, str, str, str, dict[str, Any]]],
        source_records: list[tuple[str, str, str, str | None, str, str]],
    ) -> dict[str, Any]:
        created_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._mark_contested()
        with self.connection:
            self.connection.execute(
                "INSERT INTO graph_versions VALUES (0, ?, ?, ?)",
                (snapshot_id, created_at, "Initial integrated graph"),
            )
            self.connection.executemany(
                "INSERT INTO provenance_activities VALUES (?, ?, ?, ?, ?)",
                [
                    (a, b, c, d, json.dumps(e, sort_keys=True))
                    for a, b, c, d, e in activities
                ],
            )
            self.connection.executemany(
                "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)", source_records
            )
            self.connection.executemany(
                "INSERT INTO entities VALUES (?, ?, ?, ?, 0)",
                [
                    (entity_id, entity_type, name, json.dumps(ids, sort_keys=True))
                    for entity_id, (entity_type, name, ids) in self.entities.items()
                ],
            )
            self.connection.executemany(
                "INSERT INTO assertions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                list(self.assertions.values()),
            )
        return self.profile()

    def _mark_contested(self) -> None:
        single_valued = {"title", "publication_year", "work_type", "doi"}
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for assertion_id, row in self.assertions.items():
            if row[2] in single_valued and row[5] == "active":
                groups[(row[1], row[2])].append(assertion_id)
        for assertion_ids in groups.values():
            values = {
                (self.assertions[item][4] or "").strip().lower()
                for item in assertion_ids
            }
            if len(values) > 1:
                for assertion_id in assertion_ids:
                    row = list(self.assertions[assertion_id])
                    row[5] = "contested"
                    self.assertions[assertion_id] = tuple(row)

    def profile(self) -> dict[str, Any]:
        query = lambda sql: self.connection.execute(sql).fetchone()[0]
        entity_types = dict(
            self.connection.execute(
                "SELECT entity_type, COUNT(*) FROM entities GROUP BY entity_type"
            ).fetchall()
        )
        predicates = dict(
            self.connection.execute(
                "SELECT predicate, COUNT(*) FROM assertions GROUP BY predicate"
            ).fetchall()
        )
        statuses = dict(
            self.connection.execute(
                "SELECT status, COUNT(*) FROM assertions GROUP BY status"
            ).fetchall()
        )
        return {
            "graph_version": 0,
            "entities": query("SELECT COUNT(*) FROM entities"),
            "entity_types": entity_types,
            "assertions": query("SELECT COUNT(*) FROM assertions"),
            "predicates": predicates,
            "statuses": statuses,
            "source_records": query("SELECT COUNT(*) FROM source_records"),
            "provenance_coverage": query(
                "SELECT COUNT(*) FROM assertions WHERE source_record_id IS NOT NULL "
                "AND activity_id IS NOT NULL"
            ),
        }


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8")]


def build_graph(snapshot_dir: Path, output_path: Path) -> dict[str, Any]:
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    retrieved = {
        source["name"]: source.get("retrieved_at_utc")
        for source in manifest["sources"]
    }
    store = GraphStore(output_path)
    activities = []
    source_records = []

    def activity(source: str) -> str:
        activity_id = f"activity:ingest-{source}"
        activities.append(
            (
                activity_id,
                "ingestion",
                source,
                retrieved.get(source) or manifest["created_at_utc"],
                {"snapshot_id": manifest["snapshot_id"]},
            )
        )
        return activity_id

    activity_ids = {source: activity(source) for source in ("openalex", "crossref", "ror")}

    def source_record(source: str, external_id: str, payload: Any) -> str:
        record_id = f"source:{source}:{_hash(external_id)[:24]}"
        if all(item[0] != record_id for item in source_records):
            source_records.append(
                (
                    record_id,
                    source,
                    external_id,
                    retrieved.get(source),
                    activity_ids[source],
                    _hash(payload),
                )
            )
        return record_id

    selected = _load_jsonl(snapshot_dir / "cohort" / "selected_works.jsonl")
    doi_to_work: dict[str, str] = {}
    for work in selected:
        work_id = store.add_entity(
            work["id"], "Work", work.get("display_name"), {"doi": normalize_doi(work.get("doi"))}
        )
        if work.get("doi"):
            doi_to_work[normalize_doi(work["doi"])] = work_id
        record_id = source_record("openalex", work["id"], work)
        for predicate, value in (
            ("title", work.get("display_name")),
            ("doi", normalize_doi(work.get("doi"))),
            ("publication_year", work.get("publication_year")),
            ("publication_date", work.get("publication_date")),
            ("work_type", work.get("type")),
            ("language", work.get("language")),
        ):
            if value is not None:
                store.add_assertion(
                    subject_id=work_id,
                    predicate=predicate,
                    literal_value=value,
                    source_record_id=record_id,
                    activity_id=activity_ids["openalex"],
                )
        for authorship in work.get("authorships", []):
            author = authorship.get("author", {})
            if not author.get("id"):
                continue
            researcher_id = store.add_entity(
                author["id"],
                "Researcher",
                author.get("display_name"),
                {"orcid": author.get("orcid")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="authored_by",
                object_id=researcher_id,
                source_record_id=record_id,
                activity_id=activity_ids["openalex"],
                evidence={"author_position": authorship.get("author_position")},
            )
            for institution in authorship.get("institutions", []):
                institution_id = store.add_entity(
                    institution.get("ror") or institution["id"],
                    "Institution",
                    institution.get("display_name"),
                    {
                        "ror": institution.get("ror"),
                        "openalex": institution.get("id"),
                        "country_code": institution.get("country_code"),
                    },
                )
                store.add_assertion(
                    subject_id=researcher_id,
                    predicate="affiliated_with",
                    object_id=institution_id,
                    source_record_id=record_id,
                    activity_id=activity_ids["openalex"],
                    evidence={"work_id": work_id},
                )
        location = work.get("primary_location") or {}
        source = location.get("source") or {}
        if source.get("id"):
            venue_id = store.add_entity(
                source["id"],
                "Venue",
                source.get("display_name"),
                {"issn_l": source.get("issn_l"), "issn": source.get("issn")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="published_in",
                object_id=venue_id,
                source_record_id=record_id,
                activity_id=activity_ids["openalex"],
            )
        for topic in work.get("topics", []):
            topic_id = store.add_entity(topic["id"], "Topic", topic.get("display_name"))
            store.add_assertion(
                subject_id=work_id,
                predicate="has_topic",
                object_id=topic_id,
                confidence=topic.get("score"),
                source_record_id=record_id,
                activity_id=activity_ids["openalex"],
            )
        for funder in work.get("funders", []):
            funder_id = store.add_entity(
                funder.get("ror") or funder["id"],
                "Funder",
                funder.get("display_name"),
                {"ror": funder.get("ror"), "openalex": funder.get("id")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="funded_by",
                object_id=funder_id,
                source_record_id=record_id,
                activity_id=activity_ids["openalex"],
            )
        for referenced in work.get("referenced_works", []):
            cited_id = store.add_entity(referenced, "Work", None)
            store.add_assertion(
                subject_id=work_id,
                predicate="cites",
                object_id=cited_id,
                source_record_id=record_id,
                activity_id=activity_ids["openalex"],
            )

    crossref = _load_jsonl(snapshot_dir / "crossref" / "works.jsonl")
    for work in crossref:
        doi = normalize_doi(work.get("DOI"))
        work_id = doi_to_work.get(doi)
        if not work_id:
            continue
        record_id = source_record("crossref", doi, work)
        title = (work.get("title") or [None])[0]
        issued = ((work.get("issued") or {}).get("date-parts") or [[None]])[0]
        year = issued[0] if issued else None
        for predicate, value in (
            ("title", title),
            ("doi", doi),
            ("publication_year", year),
            ("work_type", work.get("type")),
            ("publisher", work.get("publisher")),
        ):
            if value is not None:
                store.add_assertion(
                    subject_id=work_id,
                    predicate=predicate,
                    literal_value=value,
                    source_record_id=record_id,
                    activity_id=activity_ids["crossref"],
                )
        container = (work.get("container-title") or [None])[0]
        if container:
            issn = (work.get("ISSN") or [None])[0]
            venue_id = store.add_entity(
                f"venue:issn:{issn}" if issn else f"venue:name:{_slug(container)}",
                "Venue",
                container,
                {"issn": work.get("ISSN")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="published_in",
                object_id=venue_id,
                source_record_id=record_id,
                activity_id=activity_ids["crossref"],
            )
        for author in work.get("author", []):
            name = " ".join(
                part for part in (author.get("given"), author.get("family")) if part
            )
            if not name:
                continue
            researcher_id = store.add_entity(
                author.get("ORCID") or f"researcher:crossref:{_slug(name)}:{_hash([doi, name])[:12]}",
                "Researcher",
                name,
                {"orcid": author.get("ORCID")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="authored_by",
                object_id=researcher_id,
                source_record_id=record_id,
                activity_id=activity_ids["crossref"],
            )
            for affiliation in author.get("affiliation", []):
                if affiliation.get("name"):
                    store.add_assertion(
                        subject_id=researcher_id,
                        predicate="affiliation_string",
                        literal_value=affiliation["name"],
                        status="unknown",
                        source_record_id=record_id,
                        activity_id=activity_ids["crossref"],
                        evidence={"work_id": work_id},
                    )
        for funder in work.get("funder", []) or []:
            if not funder.get("name"):
                continue
            funder_id = store.add_entity(
                f"funder:crossref:{_slug(funder['name'])}",
                "Funder",
                funder["name"],
                {"doi": funder.get("DOI")},
            )
            store.add_assertion(
                subject_id=work_id,
                predicate="funded_by",
                object_id=funder_id,
                source_record_id=record_id,
                activity_id=activity_ids["crossref"],
            )
        for reference in work.get("reference", []) or []:
            cited_doi = normalize_doi(reference.get("DOI"))
            if cited_doi:
                cited_id = store.add_entity(
                    doi_to_work.get(cited_doi, f"work:doi:{cited_doi}"),
                    "Work",
                    reference.get("article-title"),
                    {"doi": cited_doi},
                )
                store.add_assertion(
                    subject_id=work_id,
                    predicate="cites",
                    object_id=cited_id,
                    source_record_id=record_id,
                    activity_id=activity_ids["crossref"],
                )

    organizations = _load_jsonl(snapshot_dir / "ror" / "organizations.jsonl")
    for organization in organizations:
        names = organization.get("names", [])
        display = next(
            (name["value"] for name in names if "ror_display" in name.get("types", [])),
            names[0]["value"] if names else None,
        )
        institution_id = store.add_entity(
            organization["id"],
            "Institution",
            display,
            {"ror": organization["id"], "types": organization.get("types")},
        )
        record_id = source_record("ror", organization["id"], organization)
        for predicate, value in (
            ("name", display),
            ("status", organization.get("status")),
            ("established", organization.get("established")),
        ):
            if value is not None:
                store.add_assertion(
                    subject_id=institution_id,
                    predicate=predicate,
                    literal_value=value,
                    source_record_id=record_id,
                    activity_id=activity_ids["ror"],
                )
        for location in organization.get("locations", []):
            details = location.get("geonames_details", {})
            if details.get("country_code"):
                store.add_assertion(
                    subject_id=institution_id,
                    predicate="country_code",
                    literal_value=details["country_code"],
                    source_record_id=record_id,
                    activity_id=activity_ids["ror"],
                )
        for relationship in organization.get("relationships", []):
            related_id = store.add_entity(
                relationship["id"], "Institution", relationship.get("label"), {"ror": relationship["id"]}
            )
            store.add_assertion(
                subject_id=institution_id,
                predicate=f"relationship_{relationship.get('type', 'related')}",
                object_id=related_id,
                source_record_id=record_id,
                activity_id=activity_ids["ror"],
            )

    matches = _load_jsonl(snapshot_dir / "ror" / "affiliation_matches.jsonl")
    for match in matches:
        affiliation_id = store.add_entity(
            f"affiliation:{_hash(match['affiliation'])[:24]}",
            "AffiliationString",
            match["affiliation"],
        )
        record_id = source_record("ror", f"affiliation:{match['affiliation']}", match)
        store.add_assertion(
            subject_id=affiliation_id,
            predicate="affiliation_string",
            literal_value=match["affiliation"],
            status="unknown",
            source_record_id=record_id,
            activity_id=activity_ids["ror"],
        )
        for candidate in match.get("candidates", []):
            if not candidate.get("ror_id"):
                continue
            institution_id = store.add_entity(
                candidate["ror_id"], "Institution", None, {"ror": candidate["ror_id"]}
            )
            store.add_assertion(
                subject_id=affiliation_id,
                predicate="candidate_institution",
                object_id=institution_id,
                status="unknown",
                confidence=candidate.get("score"),
                source_record_id=record_id,
                activity_id=activity_ids["ror"],
                evidence={
                    "chosen": candidate.get("chosen"),
                    "matching_type": candidate.get("matching_type"),
                    "substring": candidate.get("substring"),
                },
            )

    return store.finish(
        snapshot_id=manifest["snapshot_id"],
        activities=activities,
        source_records=source_records,
    )
