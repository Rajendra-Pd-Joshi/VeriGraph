import json
import unittest
from pathlib import Path

from verigraph.reliability_triage import (
    adjudication_queue,
    capped_source_weights,
    evaluate_reliability_qa,
    leave_one_source_out_triage,
    reliability_aware_answer,
    run_triage,
    triage_case,
    value_support,
)

ROOT = Path(__file__).resolve().parents[1]


def natural_case(category="work_type_taxonomy", features=None, assertions=None):
    return {
        "case_id": "natural:test",
        "category": category,
        "subject_id": "https://openalex.org/W1",
        "predicate": "work_type",
        "split": "test",
        "context": {},
        "features": features or {},
        "assertions": assertions
        or [
            {
                "assertion_id": "a1",
                "predicate": "work_type",
                "object_id": None,
                "object_name": None,
                "literal_value": "article",
                "status": "contested",
                "source": "openalex",
                "source_record_id": "s1",
                "evidence": {},
            },
            {
                "assertion_id": "a2",
                "predicate": "work_type",
                "object_id": None,
                "object_name": None,
                "literal_value": "journal-article",
                "status": "contested",
                "source": "crossref",
                "source_record_id": "s2",
                "evidence": {},
            },
        ],
        "adjudication": {"label": None, "adjudicator": None, "rationale": None},
    }


def qa_question(statuses):
    return {
        "question_id": "qa:test",
        "question_type": "publication_year_of_work",
        "predicate": "publication_year",
        "multi_valued": False,
        "subject_id": "https://openalex.org/W1",
        "question": "In what year?",
        "assertions": [
            {
                "assertion_id": f"a{i}",
                "object_id": None,
                "literal_value": value,
                "status": status,
                "source_record_id": f"s{i}",
                "source": source,
                "object_name": None,
                "subject_name": "Work",
            }
            for i, (value, status, source) in enumerate(statuses)
        ],
    }


class ReliabilityTriageTests(unittest.TestCase):
    def test_weights_are_shrunk_and_capped(self):
        profile = {
            "ror": {"reliability": {"posterior_mean": 0.9999}},
            "crossref": {"reliability": {"posterior_mean": 0.9727}},
        }
        weights = capped_source_weights(profile)
        self.assertLessEqual(weights["ror"], 0.90)
        self.assertGreater(weights["ror"], weights["crossref"])
        self.assertEqual(capped_source_weights(None), {})

    def test_repeated_assertions_from_one_source_add_nothing(self):
        one = value_support(
            [{"value": "x", "source": "openalex", "status": "active"}]
        )
        repeated = value_support(
            [{"value": "x", "source": "openalex", "status": "active"}] * 5
        )
        two_sources = value_support(
            [
                {"value": "x", "source": "openalex", "status": "active"},
                {"value": "x", "source": "crossref", "status": "active"},
            ]
        )
        self.assertEqual(one[0]["support"], repeated[0]["support"])
        self.assertGreater(two_sources[0]["support"], one[0]["support"])
        self.assertEqual(two_sources[0]["distinct_sources"], 2)

    def test_invalid_identifier_caps_support(self):
        ranked = value_support(
            [
                {
                    "value": "https://ror.org/not-valid!",
                    "source": "ror",
                    "status": "active",
                    "object_id": "https://ror.org/not-valid!",
                },
                {
                    "value": "https://ror.org/05ghs6f64",
                    "source": "wikidata",
                    "status": "active",
                    "object_id": "https://ror.org/05ghs6f64",
                },
            ],
            {"ror": 0.9, "wikidata": 0.9},
        )
        invalid = next(item for item in ranked if not item["identifier_valid"])
        self.assertLess(invalid["support"], 0.85)

    def test_benign_taxonomy_pair_is_candidate_not_label(self):
        result = triage_case(
            natural_case(features={"taxonomy_equivalent_candidate": True})
        )
        self.assertEqual(result["band"], "benign_variant_candidate")
        self.assertIsNone(result["label_prediction"])
        self.assertFalse(result["auto_close"])
        self.assertFalse(result["auto_apply"])

    def test_single_source_per_value_is_balanced_not_leader(self):
        # Even with a much higher weight for one source, one-source-per-value
        # is disagreement exposure, not corroboration.
        result = triage_case(
            natural_case(), {"openalex": 0.90, "crossref": 0.50}
        )
        self.assertEqual(result["band"], "balanced_conflict")
        self.assertEqual(result["leader"]["value"], "article")

    def test_multi_source_leader_requires_margin(self):
        assertions = [
            {
                "assertion_id": f"a{i}",
                "predicate": "title",
                "object_id": None,
                "object_name": None,
                "literal_value": value,
                "status": "active",
                "source": source,
                "source_record_id": f"s{i}",
                "evidence": {},
            }
            for i, (value, source) in enumerate(
                [("Title", "openalex"), ("Title", "crossref"), ("Other", "ror")]
            )
        ]
        result = triage_case(
            natural_case(
                category="title_variant",
                features={"title_similarity": 0.2, "normalized_equal": False},
                assertions=assertions,
            ),
            {"openalex": 0.9, "crossref": 0.9, "ror": 0.5},
        )
        self.assertEqual(result["band"], "corroborated_leader")
        self.assertIsNone(result["label_prediction"])

    def test_affiliation_name_leader_is_suggestion_only(self):
        case = natural_case(
            category="affiliation_unresolved",
            assertions=[
                {
                    "assertion_id": "a1",
                    "predicate": "candidate_institution",
                    "object_id": "https://ror.org/03kqdja62",
                    "object_name": "Vector Institute",
                    "literal_value": None,
                    "status": "unknown",
                    "source": "ror",
                    "source_record_id": "s1",
                    "evidence": {"chosen": False},
                },
                {
                    "assertion_id": "a2",
                    "predicate": "candidate_institution",
                    "object_id": "https://ror.org/00e3mqz93",
                    "object_name": None,
                    "literal_value": None,
                    "status": "unknown",
                    "source": "ror",
                    "source_record_id": "s1",
                    "evidence": {"chosen": False},
                },
            ],
        )
        case["context"] = {"affiliation_string": "Vector Institute"}
        result = triage_case(case, {"ror": 0.9})
        self.assertEqual(result["band"], "corroborated_leader")
        self.assertFalse(result["auto_apply"])

    def test_inactive_institution_needs_external_evidence(self):
        result = triage_case(
            natural_case(category="inactive_institution_affiliation")
        )
        self.assertEqual(result["band"], "needs_external_evidence")

    def test_queue_is_deterministic_priority_order(self):
        benign = triage_case(
            natural_case(features={"taxonomy_equivalent_candidate": True})
        )
        balanced = triage_case(natural_case())
        balanced["case_id"] = "natural:aaa"
        queue = adjudication_queue([benign, balanced])
        self.assertEqual(queue[0]["band"], "balanced_conflict")

    def test_leave_one_source_out_reports_flips_without_accuracy(self):
        result = leave_one_source_out_triage([natural_case()])
        self.assertEqual(result["trials"], 2)
        self.assertIn("band_flip_rate", result)
        self.assertNotIn("accuracy", json.dumps(result))

    def test_qa_ranks_contested_without_settling(self):
        question = qa_question(
            [("2024", "contested", "openalex"), ("2025", "contested", "crossref")]
        )
        prediction = reliability_aware_answer(
            question, {"openalex": 0.9, "crossref": 0.5}
        )
        self.assertEqual(prediction["behaviour"], "flag_contested")
        self.assertFalse(prediction["settled_despite_contest"])
        self.assertEqual(prediction["ranked_values"][0]["value"], "2024")
        self.assertEqual(
            {item["value"] for item in prediction["ranked_values"]},
            {"2024", "2025"},
        )

    def test_qa_unknown_abstains_but_shows_candidates(self):
        question = qa_question([("2024", "unknown", "openalex")])
        prediction = reliability_aware_answer(question)
        self.assertEqual(prediction["behaviour"], "abstain")
        self.assertEqual(prediction["values"], [])
        self.assertEqual(len(prediction["ranked_values"]), 1)

    def test_qa_evaluation_matches_provenance_behaviour(self):
        questions = [
            qa_question([("2024", "active", "openalex")]),
            qa_question(
                [("2024", "contested", "openalex"), ("2025", "contested", "crossref")]
            ),
            qa_question([("2024", "unknown", "openalex")]),
        ]
        result = evaluate_reliability_qa(questions)
        self.assertEqual(
            result["strategies"]["reliability_aware"]["exact_accuracy"],
            result["strategies"]["provenance_aware"]["exact_accuracy"],
        )
        self.assertEqual(result["contested_ranked_coverage"], 1.0)
        self.assertEqual(result["contested_large_margin_not_settled"], 0)

    def test_real_cases_triage_without_labels(self):
        cases = [
            json.loads(line)
            for line in (ROOT / "data/natural_conflicts/cases.jsonl").open(
                encoding="utf-8"
            )
            if line.strip()
        ]
        results = run_triage(cases)
        self.assertEqual(results["cases"], 390)
        self.assertFalse(results["accuracy_claimable"])
        self.assertEqual(
            results["adjudication"]["labels"], {"unlabelled": 390}
        )
        self.assertEqual(sum(results["triage"]["bands"].values()), 390)
        self.assertNotIn("downstream_qa", results)


if __name__ == "__main__":
    unittest.main()
