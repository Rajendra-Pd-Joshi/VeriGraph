import tempfile
import unittest
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS

from verigraph.graph import GraphStore
from verigraph.rdf_export import (
    VG,
    entity_uri,
    export_graph,
    predicate_term,
    shapes_graph,
    validate_graph,
)

SHA = "a" * 64


def build_db(directory: str) -> Path:
    path = Path(directory) / "graph.sqlite"
    store = GraphStore(path)
    work = store.add_entity(
        "https://openalex.org/W1", "Work", "A Title", {"doi": "10.1000/xyz"}
    )
    author = store.add_entity("https://openalex.org/A1", "Researcher", "Ada")
    store.add_assertion(
        subject_id=work, predicate="title", literal_value="A Title",
        source_record_id="source:a:1", activity_id="activity:ingest-a",
    )
    store.add_assertion(
        subject_id=work, predicate="authored_by", object_id=author,
        confidence=0.9,
        source_record_id="source:a:1", activity_id="activity:ingest-a",
    )
    # Conflicting years -> both contested, neither becomes a direct triple.
    for year, source, activity in (
        (2024, "source:a:1", "activity:ingest-a"),
        (2025, "source:b:1", "activity:ingest-b"),
    ):
        store.add_assertion(
            subject_id=work, predicate="publication_year", literal_value=year,
            source_record_id=source, activity_id=activity,
        )
    store.finish(
        snapshot_id="test",
        activities=[
            ("activity:ingest-a", "ingestion", "a", "2026-01-01T00:00:00Z", {}),
            ("activity:ingest-b", "ingestion", "b", "2026-01-01T00:00:00Z", {}),
        ],
        source_records=[
            ("source:a:1", "a", "1", None, "activity:ingest-a", SHA),
            ("source:b:1", "b", "1", None, "activity:ingest-b", SHA),
        ],
    )
    return path


class RdfExportTests(unittest.TestCase):
    def test_active_only_direct_triples_and_reified_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graph, stats = export_graph(build_db(directory))
            work = URIRef("https://openalex.org/W1")
            self.assertEqual(stats["assertions_exported"], 4)
            self.assertEqual(
                stats["assertion_statuses"], {"active": 2, "contested": 2}
            )
            self.assertEqual(stats["direct_active_triples"], 2)
            self.assertIn((work, DCTERMS.title, Literal("A Title")), graph)
            # Contested years are reified but NOT direct triples.
            self.assertEqual(list(graph.objects(work, VG.publicationYear)), [])
            assertions = list(graph.subjects(RDF.type, VG.Assertion))
            self.assertEqual(len(assertions), 4)
            for node in assertions:
                self.assertIsNotNone(graph.value(node, VG.status))
            self.assertIn((work, RDFS.label, Literal("A Title")), graph)

    def test_shacl_conforms_on_clean_export(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graph, _ = export_graph(build_db(directory))
            result = validate_graph(graph)
            self.assertTrue(result["conforms"], result["sample_violations"])
            self.assertEqual(result["violations"], 0)

    def test_shacl_catches_broken_assertions(self) -> None:
        graph = Graph()
        node = entity_uri("assertion:broken")
        graph.add((node, RDF.type, VG.Assertion))
        graph.add((node, VG.subject, URIRef("https://openalex.org/W1")))
        graph.add((node, VG.predicate, VG.title))
        # Both object AND literal, invalid status, confidence > 1, no provenance.
        graph.add((node, VG.object, URIRef("https://openalex.org/W2")))
        graph.add((node, VG.literalValue, Literal("x")))
        graph.add((node, VG.status, Literal("maybe")))
        from rdflib.namespace import XSD

        graph.add((node, VG.confidence, Literal(1.5, datatype=XSD.decimal)))
        result = validate_graph(graph)
        self.assertFalse(result["conforms"])
        components = result["violations_by_component"]
        self.assertIn("InConstraintComponent", components)
        self.assertIn("MaxInclusiveConstraintComponent", components)
        self.assertIn("MinCountConstraintComponent", components)  # provenance
        self.assertIn("XoneConstraintComponent", components)

    def test_entity_uri_minting_is_injective(self) -> None:
        ascii_doi = entity_uri("work:doi:10.1038/s42256-019-0055-y")
        unicode_doi = entity_uri("work:doi:10.1038/s42256\u2010019\u20100055\u2010y")
        self.assertNotEqual(ascii_doi, unicode_doi)
        self.assertEqual(
            entity_uri("https://openalex.org/W1"),
            URIRef("https://openalex.org/W1"),
        )

    def test_predicate_fallback_and_shapes_file_parity(self) -> None:
        self.assertEqual(predicate_term("relationship_child"), VG.relationshipChild)
        self.assertEqual(predicate_term("same_as").__str__(), "http://www.w3.org/2002/07/owl#sameAs")
        shapes_file = (
            Path(__file__).resolve().parent.parent
            / "schemas"
            / "verigraph_shapes.ttl"
        )
        file_graph = Graph()
        file_graph.parse(shapes_file, format="turtle")
        from rdflib.namespace import SH

        self.assertEqual(
            len(list(file_graph.subjects(RDF.type, SH.NodeShape))),
            len(list(shapes_graph().subjects(RDF.type, SH.NodeShape))),
        )


if __name__ == "__main__":
    unittest.main()
