import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from verigraph.natural_conflicts import (
    build_benchmark,
    cohens_kappa,
    extract_cases,
    normalize_text,
    sample_cases,
    score_predictions,
    validate_adjudication,
)


def _fixture_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE entities (entity_id TEXT, entity_type TEXT,
            canonical_name TEXT, identifiers_json TEXT, first_seen_version INTEGER);
        CREATE TABLE source_records (source_record_id TEXT, source TEXT,
            external_id TEXT, retrieved_at TEXT, activity_id TEXT, payload_sha256 TEXT);
        CREATE TABLE assertions (assertion_id TEXT, subject_id TEXT, predicate TEXT,
            object_id TEXT, literal_value TEXT, status TEXT, confidence REAL,
            source_record_id TEXT, activity_id TEXT, graph_version INTEGER,
            evidence_json TEXT);
        """
    )
    connection.executemany(
        "INSERT INTO entities VALUES (?, ?, ?, '{}', 1)",
        [
            ("work:1", "Work", "Example"),
            ("work:2", "Work", "Cited"),
            ("affiliation:1", "AffiliationString", "Example University, Nowhere"),
            ("https://ror.org/000000001", "Institution", "Example University"),
            ("wikidata:Q1", "WikidataEntity", "Example University of Nowhere"),
            ("researcher:1", "Researcher", "A. Researcher"),
        ],
    )
    connection.executemany(
        "INSERT INTO source_records VALUES (?, ?, ?, '2026-12-15', 'act', 'hash')",
        [
            ("source:openalex:1", "openalex", "1"),
            ("source:crossref:1", "crossref", "1"),
            ("source:ror:1", "ror", "1"),
            ("source:wikidata:1", "wikidata", "1"),
        ],
    )
    assertions = [
        # Contested work type: plausible taxonomy equivalent.
        ("a1", "work:1", "work_type", None, "article", "contested", "source:openalex:1"),
        ("a2", "work:1", "work_type", None, "journal-article", "contested", "source:crossref:1"),
        # Contested year.
        ("a3", "work:1", "publication_year", None, "2019", "contested", "source:openalex:1"),
        ("a4", "work:1", "publication_year", None, "2021", "contested", "source:crossref:1"),
        ("a5", "work:1", "title", None, "Example", "active", "source:openalex:1"),
        # Citation temporal anomaly.
        ("a6", "work:1", "cites", "work:2", None, "active", "source:openalex:1"),
        ("a7", "work:2", "publication_year", None, "2025", "active", "source:openalex:1"),
        # Unresolved affiliation: candidates but none chosen.
        ("a8", "affiliation:1", "candidate_institution", "https://ror.org/000000001", None, "unknown", "source:ror:1"),
        # ROR vs Wikidata name + inception disagreement.
        ("a9", "https://ror.org/000000001", "same_as", "wikidata:Q1", None, "active", "source:wikidata:1"),
        ("a10", "https://ror.org/000000001", "name", None, "Example University", "active", "source:ror:1"),
        ("a11", "wikidata:Q1", "wikidata_label", None, "Example University of Nowhere", "active", "source:wikidata:1"),
        ("a12", "https://ror.org/000000001", "established", None, "1900", "active", "source:ror:1"),
        ("a13", "wikidata:Q1", "inception", None, "+1950-01-01T00:00:00Z", "active", "source:wikidata:1"),
        # Inactive institution affiliation.
        ("a14", "https://ror.org/000000001", "status", None, "inactive", "active", "source:ror:1"),
        ("a15", "researcher:1", "affiliated_with", "https://ror.org/000000001", None, "active", "source:openalex:1"),
    ]
    connection.executemany(
        "INSERT INTO assertions VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 'act', 1, '{}')",
        assertions,
    )
    connection.commit()
    connection.close()


class NaturalConflictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.database = Path(self.tmp.name) / "graph.sqlite"
        _fixture_database(self.database)
        self.cases = extract_cases(self.database)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_extracts_each_category_unlabelled_with_provenance(self) -> None:
        categories = {case["category"] for case in self.cases}
        self.assertEqual(
            categories,
            {
                "work_type_taxonomy",
                "publication_year_conflict",
                "citation_temporal_anomaly",
                "affiliation_unresolved",
                "institution_name_variant",
                "institution_inception_conflict",
                "inactive_institution_affiliation",
            },
        )
        for case in self.cases:
            self.assertIsNone(case["adjudication"]["label"])
            self.assertTrue(case["assertions"])
            self.assertTrue(
                all(a["source_record_id"] for a in case["assertions"])
            )
        work_type = next(c for c in self.cases if c["category"] == "work_type_taxonomy")
        self.assertTrue(work_type["features"]["taxonomy_equivalent_candidate"])
        year = next(
            c for c in self.cases if c["category"] == "publication_year_conflict"
        )
        self.assertEqual(year["features"]["year_delta"], 2)

    def test_extraction_and_sampling_are_deterministic(self) -> None:
        self.assertEqual(self.cases, extract_cases(self.database))
        self.assertEqual(sample_cases(self.cases, 1), sample_cases(self.cases, 1))
        self.assertLessEqual(len(sample_cases(self.cases, 1)), 7)

    def test_build_benchmark_writes_manifest_without_labels(self) -> None:
        output = Path(self.tmp.name) / "cases.jsonl"
        manifest_path = Path(self.tmp.name) / "manifest.json"
        manifest = build_benchmark(self.database, output, manifest_path)
        self.assertFalse(manifest["labelled"])
        self.assertTrue(manifest["adjudication_required"])
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual(len(rows), manifest["cases"])
        report = validate_adjudication(rows)
        self.assertTrue(report["valid"])
        self.assertEqual(report["labelled_fraction"], 0.0)

    def test_adjudication_validation_and_scoring_exclude_contested(self) -> None:
        cases = [dict(case) for case in self.cases[:3]]
        for case, label in zip(
            cases, ["first_correct", "contested", "insufficient_evidence"]
        ):
            case["adjudication"] = {
                "label": label,
                "adjudicator": "annotator-a",
                "rationale": "checked primary source",
            }
        self.assertTrue(validate_adjudication(cases)["valid"])
        result = score_predictions(
            cases, {cases[0]["case_id"]: "first_correct"}
        )
        self.assertEqual(result["scored"], 1)
        self.assertEqual(result["accuracy_on_decisive_adjudicated"], 1.0)
        self.assertEqual(result["contested_excluded"], 1)
        self.assertEqual(result["insufficient_evidence_excluded"], 1)

        cases[0]["adjudication"] = {"label": "made_up", "adjudicator": "x"}
        self.assertFalse(validate_adjudication(cases)["valid"])

    def test_kappa_and_normalization(self) -> None:
        self.assertEqual(cohens_kappa(["a", "b"], ["a", "b"]), 1.0)
        self.assertLess(cohens_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]), 0.1)
        self.assertEqual(
            normalize_text("<i>Gaia</i>\n Data  Release"), "gaia data release"
        )


if __name__ == "__main__":
    unittest.main()
