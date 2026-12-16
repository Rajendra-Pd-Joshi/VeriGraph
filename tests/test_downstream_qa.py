import tempfile
import unittest
from pathlib import Path

from verigraph.downstream_qa import (
    answer,
    build_questions,
    evaluate_downstream_qa,
    gold_answer,
    leave_one_source_out,
)
from verigraph.graph import GraphStore

SHA = "b" * 64


def build_db(directory: str) -> Path:
    path = Path(directory) / "graph.sqlite"
    store = GraphStore(path)
    work = store.add_entity("https://openalex.org/W1", "Work", "A Title")
    author = store.add_entity("https://openalex.org/A1", "Researcher", "Ada")
    candidate = store.add_entity("https://ror.org/01", "Institution", "Example U")
    affiliation = store.add_entity("affiliation:example", "AffiliationString", "Example")
    # Agreeing title from two sources -> active, two supporting sources.
    for source in ("openalex", "crossref"):
        store.add_assertion(
            subject_id=work, predicate="title", literal_value="A Title",
            source_record_id=f"source:{source}:1",
            activity_id=f"activity:ingest-{source}",
        )
        store.add_assertion(
            subject_id=work, predicate="authored_by", object_id=author,
            source_record_id=f"source:{source}:1",
            activity_id=f"activity:ingest-{source}",
        )
    # Conflicting years -> contested; correct behaviour is to flag, not pick.
    store.add_assertion(
        subject_id=work, predicate="publication_year", literal_value=2024,
        source_record_id="source:openalex:1", activity_id="activity:ingest-openalex",
    )
    store.add_assertion(
        subject_id=work, predicate="publication_year", literal_value=2025,
        source_record_id="source:crossref:1", activity_id="activity:ingest-crossref",
    )
    # Unknown candidate institution -> correct behaviour is to abstain.
    store.add_assertion(
        subject_id=affiliation, predicate="candidate_institution",
        object_id=candidate, status="unknown",
        source_record_id="source:ror:1", activity_id="activity:ingest-ror",
    )
    store.finish(
        snapshot_id="test",
        activities=[
            (f"activity:ingest-{s}", "ingestion", s, "2026-01-01T00:00:00Z", {})
            for s in ("openalex", "crossref", "ror")
        ],
        source_records=[
            (f"source:{s}:1", s, "1", None, f"activity:ingest-{s}", SHA)
            for s in ("openalex", "crossref", "ror")
        ],
    )
    return path


class DownstreamQaTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = build_db(self._tmp.name)
        self.questions = {
            q["question_type"]: q for q in build_questions(self.db)
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_gold_behaviours_follow_status(self) -> None:
        self.assertEqual(
            gold_answer(self.questions["title_of_work"])["behaviour"], "answer"
        )
        self.assertEqual(
            gold_answer(self.questions["publication_year_of_work"])["behaviour"],
            "flag_contested",
        )
        self.assertEqual(
            gold_answer(
                self.questions["candidate_institution_for_affiliation"]
            )["behaviour"],
            "abstain",
        )

    def test_provenance_aware_flags_contested_and_abstains_on_unknown(self) -> None:
        year = answer(self.questions["publication_year_of_work"], "provenance_aware")
        self.assertEqual(year["behaviour"], "flag_contested")
        self.assertEqual(year["values"], ["2024", "2025"])
        self.assertEqual({c["source"] for c in year["citations"]},
                         {"openalex", "crossref"})
        candidate = answer(
            self.questions["candidate_institution_for_affiliation"],
            "provenance_aware",
        )
        self.assertEqual(candidate, {"behaviour": "abstain", "values": [],
                                     "citations": []})

    def test_naive_first_presents_contested_and_unknown_as_fact(self) -> None:
        year = answer(self.questions["publication_year_of_work"], "naive_first")
        self.assertEqual(year["behaviour"], "answer")
        self.assertEqual(len(year["values"]), 1)
        candidate = answer(
            self.questions["candidate_institution_for_affiliation"], "naive_first"
        )
        self.assertEqual(candidate["values"], ["https://ror.org/01"])

    def test_citations_cover_all_supporting_sources(self) -> None:
        title = answer(self.questions["title_of_work"], "provenance_aware")
        self.assertEqual({c["source"] for c in title["citations"]},
                         {"openalex", "crossref"})
        naive = answer(self.questions["title_of_work"], "naive_first")
        self.assertEqual(len(naive["citations"]), 1)
        bare = answer(self.questions["title_of_work"], "no_citation")
        self.assertEqual(bare["values"], title["values"])
        self.assertEqual(bare["citations"], [])

    def test_evaluation_and_leave_one_source_out(self) -> None:
        report = evaluate_downstream_qa(self.db)
        aware = report["strategies"]["provenance_aware"]
        naive = report["strategies"]["naive_first"]
        self.assertEqual(aware["exact_accuracy"], 1.0)
        self.assertEqual(aware["unsupported_claim_rate"], 0.0)
        self.assertLess(naive["exact_accuracy"], 1.0)
        self.assertGreater(naive["unsupported_claim_rate"], 0.0)
        self.assertEqual(
            report["strategies"]["no_citation"]["citation_coverage"], 0.0
        )
        loso = leave_one_source_out(self.db)
        title = loso["title:predict_from_openalex_score_crossref"]
        self.assertEqual(title["works_scored"], 1)
        self.assertEqual(title["exact_value_agreement"], 1.0)
        year = loso["publication_year:predict_from_openalex_score_crossref"]
        self.assertEqual(year["exact_value_agreement"], 0.0)
        self.assertEqual(year["share_flagged_contested_in_store"], 1.0)

    def test_question_sampling_is_deterministic(self) -> None:
        again = build_questions(self.db)
        self.assertEqual(
            [q["question_id"] for q in again],
            [q["question_id"] for q in build_questions(self.db)],
        )


if __name__ == "__main__":
    unittest.main()
