"""Wikidata expansion from ROR external identifiers."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

API = "https://www.wikidata.org/w/api.php"
CLAIM_PROPERTIES = {"P31", "P17", "P159", "P571", "P749", "P856"}


def ror_wikidata_links(snapshot_dir: Path) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    path = snapshot_dir / "ror" / "organizations.jsonl"
    for line in path.open(encoding="utf-8"):
        record = json.loads(line)
        for external in record.get("external_ids", []):
            if external.get("type") == "wikidata":
                for qid in external.get("all", []):
                    links.append({"ror_id": record["id"], "wikidata_id": qid})
    return links


def _compact_entity(entity: dict[str, Any], requested_id: str | None = None) -> dict[str, Any]:
    claims: dict[str, list[Any]] = {}
    for prop, statements in entity.get("claims", {}).items():
        if prop not in CLAIM_PROPERTIES:
            continue
        values = []
        for statement in statements:
            datavalue = statement.get("mainsnak", {}).get("datavalue", {})
            value = datavalue.get("value")
            if isinstance(value, dict) and "id" in value:
                values.append(value["id"])
            elif isinstance(value, dict) and "time" in value:
                values.append(value["time"])
            elif isinstance(value, str):
                values.append(value)
        if values:
            claims[prop] = values
    return {
        "id": requested_id or entity.get("id"),
        "canonical_id": entity.get("id"),
        "label": entity.get("labels", {}).get("en", {}).get("value"),
        "description": entity.get("descriptions", {}).get("en", {}).get("value"),
        "claims": claims,
        "missing": "missing" in entity,
    }


def fetch_wikidata(snapshot_dir: Path, *, pause_seconds: float = 0.15) -> dict[str, Any]:
    links = ror_wikidata_links(snapshot_dir)
    qids = sorted({link["wikidata_id"] for link in links})
    entities: list[dict[str, Any]] = []
    requests = 0
    for start in range(0, len(qids), 50):
        batch = qids[start : start + 50]
        query = urllib.parse.urlencode(
            {
                "action": "wbgetentities",
                "format": "json",
                "ids": "|".join(batch),
                "props": "labels|descriptions|claims",
                "languages": "en",
            }
        )
        request = urllib.request.Request(
            f"{API}?{query}",
            headers={"User-Agent": "VeriGraph/0.1 research prototype"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.load(response)
        requests += 1
        entities.extend(_compact_entity(payload["entities"][qid], qid) for qid in batch)
        if pause_seconds:
            time.sleep(pause_seconds)

    output_dir = snapshot_dir / "wikidata"
    output_dir.mkdir(parents=True, exist_ok=True)
    entities_path = output_dir / "entities.jsonl"
    links_path = output_dir / "ror_links.json"
    entities_path.write_text(
        "".join(json.dumps(entity, sort_keys=True) + "\n" for entity in entities),
        encoding="utf-8",
    )
    links_path.write_text(json.dumps(links, indent=2) + "\n", encoding="utf-8")
    return {
        "links": len(links),
        "unique_qids": len(qids),
        "entities": len(entities),
        "missing": sum(entity["missing"] for entity in entities),
        "requests": requests,
        "entities_sha256": hashlib.sha256(entities_path.read_bytes()).hexdigest(),
        "links_sha256": hashlib.sha256(links_path.read_bytes()).hexdigest(),
    }


def expand_graph(snapshot_dir: Path) -> dict[str, Any]:
    database = snapshot_dir / "graph" / "verigraph.sqlite"
    entities = [
        json.loads(line)
        for line in (snapshot_dir / "wikidata" / "entities.jsonl").open(encoding="utf-8")
    ]
    links = json.loads((snapshot_dir / "wikidata" / "ror_links.json").read_text())
    entity_by_qid = {entity["id"]: entity for entity in entities}
    connection = sqlite3.connect(database)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    activity_id = "activity:wikidata-expansion-v1"
    inserted_assertions = 0
    with connection:
        connection.execute(
            "INSERT OR IGNORE INTO provenance_activities VALUES (?, ?, ?, ?, ?)",
            (
                activity_id,
                "wikidata_expansion",
                "VeriGraph",
                now,
                json.dumps({"source": "Wikidata", "licence": "CC0"}),
            ),
        )
        for entity in entities:
            qid = entity["id"]
            source_record_id = f"source:wikidata:{qid}"
            payload_hash = hashlib.sha256(
                json.dumps(entity, sort_keys=True).encode()
            ).hexdigest()
            connection.execute(
                "INSERT OR IGNORE INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
                (source_record_id, "wikidata", qid, now, activity_id, payload_hash),
            )
            connection.execute(
                "INSERT OR IGNORE INTO entities VALUES (?, ?, ?, ?, 1)",
                (
                    f"wikidata:{qid}",
                    "WikidataEntity",
                    entity.get("label"),
                    json.dumps({"wikidata": qid}),
                ),
            )

        def assertion(subject: str, predicate: str, object_id=None, literal=None, source=None):
            nonlocal inserted_assertions
            assertion_id = "assertion:" + hashlib.sha256(
                json.dumps([subject, predicate, object_id, literal, source]).encode()
            ).hexdigest()[:32]
            cursor = connection.execute(
                "INSERT OR IGNORE INTO assertions VALUES (?, ?, ?, ?, ?, 'active', 0.95, ?, ?, 1, ?)",
                (
                    assertion_id,
                    subject,
                    predicate,
                    object_id,
                    literal,
                    source,
                    activity_id,
                    json.dumps({"source": "Wikidata"}),
                ),
            )
            inserted_assertions += cursor.rowcount

        for link in links:
            qid = link["wikidata_id"]
            source = f"source:wikidata:{qid}"
            assertion(link["ror_id"], "same_as", object_id=f"wikidata:{qid}", source=source)

        property_names = {
            "P31": "instance_of_qid",
            "P17": "country_qid",
            "P159": "headquarters_qid",
            "P571": "inception",
            "P749": "parent_organisation_qid",
            "P856": "official_website",
        }
        for entity in entities:
            qid = entity["id"]
            subject = f"wikidata:{qid}"
            source = f"source:wikidata:{qid}"
            if entity.get("label"):
                assertion(subject, "wikidata_label", literal=entity["label"], source=source)
            if entity.get("description"):
                assertion(
                    subject,
                    "wikidata_description",
                    literal=entity["description"],
                    source=source,
                )
            for prop, values in entity.get("claims", {}).items():
                for value in values:
                    assertion(
                        subject,
                        property_names[prop],
                        literal=str(value),
                        source=source,
                    )

    counts = {
        "entities": connection.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
        "assertions": connection.execute("SELECT COUNT(*) FROM assertions").fetchone()[0],
        "wikidata_entities": connection.execute(
            "SELECT COUNT(*) FROM entities WHERE entity_type='WikidataEntity'"
        ).fetchone()[0],
        "same_as_assertions": connection.execute(
            "SELECT COUNT(*) FROM assertions WHERE predicate='same_as'"
        ).fetchone()[0],
        "inserted_assertions": inserted_assertions,
        "claim_properties": dict(
            Counter(
                prop
                for entity in entities
                for prop in entity.get("claims", {})
            )
        ),
    }
    return counts
