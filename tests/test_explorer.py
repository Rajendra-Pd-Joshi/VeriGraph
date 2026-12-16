import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from verigraph.explorer import (
    build_explorer_payload,
    connect_readonly,
    contested_queue,
    entity_detail,
    evaluation_dashboard,
    graph_summary,
    neighbourhood,
    search_entities,
)
from verigraph.graph import GraphStore

SHA = "c" * 64
WORK = "https://openalex.org/W1"


def build_db(directory: str) -> Path:
    path = Path(directory) / "graph.sqlite"
    store = GraphStore(path)
    work = store.add_entity(WORK, "Work", "100% Provenance_Study")
    author = store.add_entity("https://openalex.org/A1", "Researcher", "Ada")
    cited = store.add_entity("https://openalex.org/W2", "Work", "Cited Work")
    for source in ("openalex", "crossref"):
        store.add_assertion(
            subject_id=work, predicate="authored_by", object_id=author,
            source_record_id=f"source:{source}:1",
            activity_id=f"activity:ingest-{source}",
        )
    store.add_assertion(
        subject_id=work, predicate="cites", object_id=cited,
        source_record_id="source:openalex:1",
        activity_id="activity:ingest-openalex",
    )
    store.add_assertion(
        subject_id=work, predicate="publication_year", literal_value=2024,
        source_record_id="source:openalex:1",
        activity_id="activity:ingest-openalex",
    )
    store.add_assertion(
        subject_id=work, predicate="publication_year", literal_value=2025,
        source_record_id="source:crossref:1",
        activity_id="activity:ingest-crossref",
    )
    store.finish(
        snapshot_id="test",
        activities=[
            (f"activity:ingest-{s}", "ingestion", s, "2026-01-01T00:00:00Z", {})
            for s in ("openalex", "crossref")
        ],
        source_records=[
            (f"source:{s}:1", s, "1", None, f"activity:ingest-{s}", SHA)
            for s in ("openalex", "crossref")
        ],
    )
    store.connection.close()
    return path


class ExplorerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = build_db(self._tmp.name)
        self.conn = connect_readonly(self.db)

    def tearDown(self) -> None:
        self.conn.close()
        self._tmp.cleanup()

    def test_connection_is_readonly(self) -> None:
        with self.assertRaises(sqlite3.OperationalError):
            self.conn.execute("DELETE FROM entities")

    def test_search_escapes_like_wildcards_and_injection(self) -> None:
        # '%' and '_' must match literally, not as wildcards.
        self.assertEqual(
            [e["entity_id"] for e in search_entities(self.conn, "100%")], [WORK]
        )
        self.assertEqual(search_entities(self.conn, "%"), [
            e for e in search_entities(self.conn, "100%")])
        self.assertEqual(
            search_entities(self.conn, "' OR 1=1 --"), []
        )
        self.assertEqual(search_entities(self.conn, "  "), [])
        self.assertEqual(
            [e["entity_id"] for e in search_entities(
                self.conn, "provenance", entity_type="Work")], [WORK])
        self.assertEqual(
            search_entities(self.conn, "provenance", entity_type="Researcher"), [])

    def test_entity_detail_keeps_contested_values_with_sources(self) -> None:
        detail = entity_detail(self.conn, WORK)
        self.assertTrue(detail["has_contested"])
        years = next(p for p in detail["predicates"]
                     if p["predicate"] == "publication_year")
        self.assertEqual(sorted(years["values"]), ["2024", "2025"])
        self.assertEqual(years["statuses"], {"contested": 2})
        self.assertEqual(years["sources"], {"openalex": 1, "crossref": 1})
        # Contested assertions sort before active ones.
        self.assertEqual(detail["outgoing"][0]["status"], "contested")
        self.assertIsNone(entity_detail(self.conn, "https://example.org/nope"))

    def test_neighbourhood_caps_and_excludes_predicates(self) -> None:
        hood = neighbourhood(self.conn, WORK, exclude_predicates=("cites",))
        self.assertEqual(hood["excluded_predicates"], ["cites"])
        self.assertNotIn("https://openalex.org/W2",
                         {n["entity_id"] for n in hood["nodes"]})
        self.assertFalse(hood["truncated"])
        capped = neighbourhood(self.conn, WORK, max_nodes=1)
        self.assertTrue(capped["truncated"])
        self.assertIsNone(neighbourhood(self.conn, "missing"))

    def test_summary_and_contested_queue(self) -> None:
        summary = graph_summary(self.conn)
        self.assertEqual(summary["entities"], 3)
        self.assertEqual(summary["statuses"]["contested"], 2)
        self.assertEqual(summary["contested_subjects"], 1)
        queue = contested_queue(self.conn)
        self.assertEqual(queue[0]["subject_id"], WORK)
        self.assertEqual(
            {(v["literal_value"], v["source"]) for v in queue[0]["values"]},
            {("2024", "openalex"), ("2025", "crossref")},
        )

    def test_dashboard_copies_values_and_marks_missing(self) -> None:
        reports = Path(self._tmp.name) / "reports"
        reports.mkdir()
        (reports / "evaluation_results.json").write_text(json.dumps({
            "benchmark_version": "0.1.0",
            "limitations": ["synthetic only"],
            "methods": {"hybrid": {"cases": 600, "exact_repair_accuracy": 1.0,
                                   "action_accuracy": 1.0,
                                   "human_routing_rate": 0.333}},
        }))
        panels = {p["id"]: p for p in evaluation_dashboard(reports)["panels"]}
        self.assertEqual(panels["repair_benchmark"]["status"], "ok")
        self.assertEqual(
            panels["repair_benchmark"]["data"]["methods"]["hybrid"]
            ["exact_repair_accuracy"], 1.0)
        self.assertEqual(panels["repair_benchmark"]["limitations"],
                         ["synthetic only"])
        # Missing reports are explicit, never zero-filled.
        self.assertEqual(panels["downstream_qa"]["status"], "missing")
        self.assertIsNone(panels["downstream_qa"]["data"])

    def test_payload_is_bounded_and_deterministic(self) -> None:
        reports = Path(self._tmp.name) / "reports"
        reports.mkdir()
        first = build_explorer_payload(self.db, reports, Path(self._tmp.name))
        second = build_explorer_payload(self.db, reports, Path(self._tmp.name))
        self.assertEqual(
            json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(len(first["contested_examples"]), 1)
        example = first["contested_examples"][0]
        self.assertTrue(example["detail"]["has_contested"])
        self.assertEqual(example["neighbourhood"]["excluded_predicates"], ["cites"])


if __name__ == "__main__":
    unittest.main()
