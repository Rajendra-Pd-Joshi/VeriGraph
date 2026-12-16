"""RDF export and SHACL validation for the VeriGraph assertion store (Step 6.18).

Design decisions
----------------
- Every assertion is exported as a reified ``vg:Assertion`` node carrying its
  subject, predicate, object-or-literal, status, confidence and PROV-O
  provenance (source record + activity).  Nothing is dropped: contested and
  unknown assertions stay visible with their status instead of being
  silently normalised away.
- A direct triple (subject predicate object/literal) is emitted **only** for
  ``active`` assertions, so a consumer reading plain triples never mistakes a
  contested value for a settled fact.  The reified node is the audit trail;
  the direct triple is the current best view.
- Predicates map to a small ``vg:`` vocabulary, with well-known terms reused
  where they fit (``dcterms:title``, ``dcterms:issued``-style year as
  ``vg:publicationYear``, ``owl:sameAs``, ``prov:wasDerivedFrom`` /
  ``prov:wasGeneratedBy``).  Unknown predicates fall back to ``vg:<camelCase>``
  rather than being discarded.
- SHACL shapes (``schemas/verigraph_shapes.ttl``, also embedded below so the
  validator works without the file) encode the store invariants that the
  SQLite CHECK constraints cannot express across tables: exactly one of
  object/literal per assertion, status vocabulary, confidence in [0, 1],
  mandatory provenance, identifier/checksum formats, and typed entities.
  SHACL complements — it does not replace — the C1–C8 constraint engine,
  which checks cross-assertion semantics (conflicts, temporal order, …)
  that SHACL Core cannot.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, XSD

VG = Namespace("https://verigraph.example.org/vocab#")
ENTITY = Namespace("https://verigraph.example.org/entity/")

# Predicate -> RDF term.  Anything not listed falls back to vg:<camelCase>.
PREDICATE_TERMS: dict[str, URIRef] = {
    "title": DCTERMS.title,
    "name": RDFS.label,
    "wikidata_label": RDFS.label,
    "same_as": OWL.sameAs,
    "doi": VG.doi,
    "publication_year": VG.publicationYear,
    "publication_date": DCTERMS.date,
    "language": DCTERMS.language,
    "authored_by": VG.authoredBy,
    "affiliated_with": VG.affiliatedWith,
    "candidate_institution": VG.candidateInstitution,
    "published_in": VG.publishedIn,
    "has_topic": VG.hasTopic,
    "funded_by": VG.fundedBy,
    "cites": VG.cites,
    "work_type": VG.workType,
}

INTEGER_PREDICATES = {"publication_year", "inception", "established"}
STATUSES = ("active", "contested", "unknown")


def predicate_term(predicate: str) -> URIRef:
    if predicate in PREDICATE_TERMS:
        return PREDICATE_TERMS[predicate]
    camel = re.sub(r"_([a-z0-9])", lambda m: m.group(1).upper(), predicate)
    return VG[camel]


def entity_uri(entity_id: str) -> URIRef:
    """Keep dereferenceable source URIs; mint a local URI for internal ids.

    Minting must be injective: percent-encoding (not slug replacement) keeps
    ids that differ only in punctuation or Unicode dashes — e.g. a DOI with
    U+2010 hyphens vs ASCII hyphens — as distinct RDF nodes.  Slugifying
    silently merged three such duplicate Work entities in the real graph;
    SHACL caught the merge as multi-DOI works (see RDF profile report).
    """
    if entity_id.startswith(("https://", "http://")):
        return URIRef(entity_id)
    from urllib.parse import quote

    return ENTITY[quote(entity_id, safe="-._~")]


def _literal(predicate: str, value: str) -> Literal:
    if predicate in INTEGER_PREDICATES:
        try:
            return Literal(int(value), datatype=XSD.integer)
        except ValueError:
            pass
    return Literal(value)


def export_graph(
    database_path: Path, *, max_assertions: int | None = None
) -> tuple[Graph, dict[str, Any]]:
    """Export the SQLite assertion store to an rdflib Graph.

    ``max_assertions`` bounds the export deterministically (assertion_id
    order) for validation runs; entities/provenance referenced by the
    included assertions are always exported so the sample stays closed.
    """
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    graph = Graph()
    graph.bind("vg", VG)
    graph.bind("prov", PROV)
    graph.bind("dcterms", DCTERMS)

    query = "SELECT * FROM assertions ORDER BY assertion_id"
    if max_assertions is not None:
        query += f" LIMIT {int(max_assertions)}"
    assertions = [dict(row) for row in connection.execute(query)]

    referenced_entities: set[str] = set()
    referenced_sources: set[str] = set()
    referenced_activities: set[str] = set()
    for assertion in assertions:
        referenced_entities.add(assertion["subject_id"])
        if assertion["object_id"]:
            referenced_entities.add(assertion["object_id"])
        referenced_sources.add(assertion["source_record_id"])
        referenced_activities.add(assertion["activity_id"])

    entity_rows = {
        row["entity_id"]: dict(row)
        for row in connection.execute("SELECT * FROM entities")
        if max_assertions is None or row["entity_id"] in referenced_entities
    }
    for entity_id, entity in entity_rows.items():
        uri = entity_uri(entity_id)
        graph.add((uri, RDF.type, VG[entity["entity_type"]]))
        if entity["canonical_name"]:
            graph.add((uri, RDFS.label, Literal(entity["canonical_name"])))
        identifiers = json.loads(entity["identifiers_json"] or "{}")
        for scheme, value in sorted(identifiers.items()):
            values = value if isinstance(value, list) else [value]
            for item in values:
                if item:
                    graph.add((uri, VG[f"identifier_{scheme}"], Literal(str(item))))

    for row in connection.execute("SELECT * FROM provenance_activities"):
        if max_assertions is not None and row["activity_id"] not in referenced_activities:
            continue
        uri = entity_uri(row["activity_id"])
        graph.add((uri, RDF.type, PROV.Activity))
        graph.add((uri, VG.activityType, Literal(row["activity_type"])))
        graph.add((uri, PROV.wasAssociatedWith, Literal(row["agent"])))
        graph.add((uri, PROV.startedAtTime, Literal(row["started_at"])))

    for row in connection.execute("SELECT * FROM source_records"):
        if max_assertions is not None and row["source_record_id"] not in referenced_sources:
            continue
        uri = entity_uri(row["source_record_id"])
        graph.add((uri, RDF.type, VG.SourceRecord))
        graph.add((uri, VG.source, Literal(row["source"])))
        graph.add((uri, VG.externalId, Literal(row["external_id"])))
        graph.add((uri, VG.payloadSha256, Literal(row["payload_sha256"])))
        if row["retrieved_at"]:
            graph.add((uri, PROV.generatedAtTime, Literal(row["retrieved_at"])))
        graph.add((uri, PROV.wasGeneratedBy, entity_uri(row["activity_id"])))

    status_counts: Counter[str] = Counter()
    direct_triples = 0
    for assertion in assertions:
        status_counts[assertion["status"]] += 1
        node = entity_uri(assertion["assertion_id"])
        subject = entity_uri(assertion["subject_id"])
        term = predicate_term(assertion["predicate"])
        graph.add((node, RDF.type, VG.Assertion))
        graph.add((node, VG.subject, subject))
        graph.add((node, VG.predicate, term))
        if assertion["object_id"]:
            graph.add((node, VG.object, entity_uri(assertion["object_id"])))
        if assertion["literal_value"] is not None:
            graph.add(
                (node, VG.literalValue, _literal(assertion["predicate"], assertion["literal_value"]))
            )
        graph.add((node, VG.status, Literal(assertion["status"])))
        if assertion["confidence"] is not None:
            graph.add((node, VG.confidence, Literal(float(assertion["confidence"]), datatype=XSD.decimal)))
        graph.add((node, PROV.wasDerivedFrom, entity_uri(assertion["source_record_id"])))
        graph.add((node, PROV.wasGeneratedBy, entity_uri(assertion["activity_id"])))
        if assertion["status"] == "active":
            obj = (
                entity_uri(assertion["object_id"])
                if assertion["object_id"]
                else _literal(assertion["predicate"], assertion["literal_value"])
            )
            graph.add((subject, term, obj))
            direct_triples += 1

    stats = {
        "entities_exported": len(entity_rows),
        "assertions_exported": len(assertions),
        "assertion_statuses": dict(sorted(status_counts.items())),
        "direct_active_triples": direct_triples,
        "total_triples": len(graph),
        "bounded_sample": max_assertions is not None,
    }
    return graph, stats


SHAPES_TTL = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix vg: <https://verigraph.example.org/vocab#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

vg:AssertionShape a sh:NodeShape ;
    sh:targetClass vg:Assertion ;
    sh:property [ sh:path vg:subject ; sh:minCount 1 ; sh:maxCount 1 ;
                  sh:nodeKind sh:IRI ] ;
    sh:property [ sh:path vg:predicate ; sh:minCount 1 ; sh:maxCount 1 ;
                  sh:nodeKind sh:IRI ] ;
    sh:property [ sh:path vg:status ; sh:minCount 1 ; sh:maxCount 1 ;
                  sh:in ( "active" "contested" "unknown" ) ] ;
    sh:property [ sh:path vg:confidence ; sh:maxCount 1 ;
                  sh:minInclusive 0 ; sh:maxInclusive 1 ] ;
    sh:property [ sh:path prov:wasDerivedFrom ; sh:minCount 1 ] ;
    sh:property [ sh:path prov:wasGeneratedBy ; sh:minCount 1 ] ;
    sh:xone (
        [ sh:property [ sh:path vg:object ; sh:minCount 1 ; sh:maxCount 1 ;
                        sh:nodeKind sh:IRI ] ;
          sh:property [ sh:path vg:literalValue ; sh:maxCount 0 ] ]
        [ sh:property [ sh:path vg:literalValue ; sh:minCount 1 ; sh:maxCount 1 ] ;
          sh:property [ sh:path vg:object ; sh:maxCount 0 ] ]
    ) .

vg:SourceRecordShape a sh:NodeShape ;
    sh:targetClass vg:SourceRecord ;
    sh:property [ sh:path vg:source ; sh:minCount 1 ; sh:maxCount 1 ] ;
    sh:property [ sh:path vg:externalId ; sh:minCount 1 ; sh:maxCount 1 ] ;
    sh:property [ sh:path vg:payloadSha256 ; sh:minCount 1 ; sh:maxCount 1 ;
                  sh:pattern "^[0-9a-f]{64}$" ] ;
    sh:property [ sh:path prov:wasGeneratedBy ; sh:minCount 1 ] .

vg:ActivityShape a sh:NodeShape ;
    sh:targetClass prov:Activity ;
    sh:property [ sh:path vg:activityType ; sh:minCount 1 ; sh:maxCount 1 ] ;
    sh:property [ sh:path prov:wasAssociatedWith ; sh:minCount 1 ] .

vg:WorkShape a sh:NodeShape ;
    sh:targetClass vg:Work ;
    sh:property [ sh:path vg:identifier_doi ; sh:maxCount 1 ] .
"""


def shapes_graph() -> Graph:
    graph = Graph()
    graph.parse(data=SHAPES_TTL, format="turtle")
    return graph


def validate_graph(graph: Graph) -> dict[str, Any]:
    """Run SHACL validation; return conformance and violation summary."""
    from pyshacl import validate

    conforms, report_graph, _text = validate(
        graph, shacl_graph=shapes_graph(), inference="none", meta_shacl=False
    )
    SH = Namespace("http://www.w3.org/ns/shacl#")
    violations: list[dict[str, str]] = []
    for result in report_graph.subjects(RDF.type, SH.ValidationResult):
        def one(predicate: URIRef) -> str:
            value = report_graph.value(result, predicate)
            return str(value) if value is not None else ""

        violations.append(
            {
                "focus_node": one(SH.focusNode),
                "path": one(SH.resultPath),
                "component": one(SH.sourceConstraintComponent),
                "message": one(SH.resultMessage),
            }
        )
    by_component = Counter(v["component"].rsplit("#", 1)[-1] for v in violations)
    return {
        "conforms": bool(conforms),
        "violations": len(violations),
        "violations_by_component": dict(sorted(by_component.items())),
        "sample_violations": violations[:10],
    }


def write_export(
    database_path: Path, output_dir: Path, *, max_assertions: int | None = None
) -> dict[str, Any]:
    graph, stats = export_graph(database_path, max_assertions=max_assertions)
    output_dir.mkdir(parents=True, exist_ok=True)
    ttl_path = output_dir / "verigraph.ttl"
    graph.serialize(destination=str(ttl_path), format="turtle")
    (output_dir / "verigraph_shapes.ttl").write_text(SHAPES_TTL.strip() + "\n")
    validation = validate_graph(graph)
    report = {
        **stats,
        "validation": validation,
        "ttl_sha256": hashlib.sha256(ttl_path.read_bytes()).hexdigest(),
        "ttl_bytes": ttl_path.stat().st_size,
    }
    (output_dir / "rdf_validation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    return report
