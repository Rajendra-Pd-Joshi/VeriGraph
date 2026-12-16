import copy
import unittest

from verigraph.ml_baseline import (
    CONFIGS,
    LogisticRegression,
    TfidfEmbedder,
    resolve_target,
    run_experiment,
    structured_features,
)


def _case(split, action, predicate, **extra):
    case = {
        "case_id": f"case:{split}-{action}-{predicate}",
        "case_type": "synthetic",
        "split": split,
        "corrupted_assertion": {"predicate": predicate, "subject_id": "https://openalex.org/W1"},
        "work": {
            "title": "A study of knowledge graphs",
            "authors": [{"entity_id": "https://openalex.org/A1", "name": "Ada Lovelace"}],
            "venues": [{"entity_id": "https://openalex.org/S1", "name": "Journal of Graphs"}],
            "doi": "10.1000/xyz",
            "publication_year": "2021",
        },
        "evidence": [],
        "expected_repair": {"action": action},
    }
    case["corrupted_assertion"].update(extra)
    return case


def _toy_cases():
    cases = []
    specs = [
        ("merge", "authored_by", {"object_name": "Ada Lovelace",
                                  "object_id": "https://openalex.org/A1#duplicate"}),
        ("split", "authored_by", {"object_id": "https://openalex.org/A1",
                                  "merged_researcher_ids": ["https://openalex.org/A1", "https://openalex.org/A2"]}),
        ("replace", "doi", {"literal_value": "10.1000-xyz"}),
        ("reject", "funded_by", {"object_name": "Some Funder",
                                 "object_id": "https://ror.org/123", "evidence": []}),
    ]
    for split, repeats in (("train", 8), ("validation", 2), ("test", 2)):
        for action, predicate, extra in specs:
            for _ in range(repeats):
                cases.append(_case(split, action, predicate, **copy.deepcopy(extra)))
    return cases


class MlBaselineTests(unittest.TestCase):
    def test_structured_features_exclude_label_and_case_type(self):
        case = _case("train", "merge", "authored_by", object_name="Ada Lovelace")
        case["evidence"] = [{"type": "same_name_and_work"}]
        feats = structured_features(case)
        self.assertFalse(any(k in ("merge", "synthetic") or "case_type" in k for k in feats))
        self.assertFalse(any(k.startswith("evidence_type=") for k in feats))
        leaked = structured_features(case, include_evidence_types=True)
        self.assertIn("evidence_type=same_name_and_work", leaked)

    def test_tfidf_fit_is_train_only_and_deterministic(self):
        embedder = TfidfEmbedder(min_df=1).fit(["knowledge graphs repair"])
        self.assertNotIn("w:unseen", embedder.idf)
        self.assertEqual(
            embedder.transform("knowledge graphs"),
            embedder.transform("knowledge graphs"),
        )
        self.assertEqual(embedder.transform("completely unseen words"), {})

    def test_logistic_regression_learns_separable_toy(self):
        vectors = [{"a": 1.0}, {"b": 1.0}, {"c": 1.0}, {"d": 1.0}] * 5
        labels = ["merge", "split", "replace", "reject"] * 5
        model = LogisticRegression(epochs=200).fit(vectors, labels)
        for vec, label in zip(vectors[:4], labels[:4]):
            probs = model.predict_proba(vec)
            self.assertEqual(max(probs, key=probs.get), label)

    def test_resolver_fills_targets_without_case_type(self):
        merge = _case("test", "merge", "authored_by", object_name="Ada Lovelace")
        self.assertEqual(
            resolve_target(merge, "merge")["target_id"], "https://openalex.org/A1"
        )
        doi = _case("test", "replace", "doi", literal_value="10.1000-xyz")
        self.assertEqual(resolve_target(doi, "replace")["target_value"], "10.1000/xyz")
        year = _case("test", "replace", "publication_year", literal_value="2023")
        self.assertEqual(resolve_target(year, "replace")["target_value"], "2021")
        aff = _case("test", "replace", "affiliated_with", object_name="Wrong Org")
        aff["evidence"] = [{"institution": {"entity_id": "https://ror.org/right"}}]
        self.assertEqual(
            resolve_target(aff, "replace")["target_id"], "https://ror.org/right"
        )
        self.assertEqual(resolve_target(merge, "reject"), {"action": "reject"})

    def test_experiment_runs_all_ablations_and_reports_splits(self):
        results = run_experiment(_toy_cases())
        self.assertEqual(set(results["configs"]), set(CONFIGS))
        self.assertEqual(
            results["protocol"]["split_sizes"],
            {"train": 32, "validation": 8, "test": 8},
        )
        combined = results["configs"]["text_plus_structured"]["test"]
        self.assertGreaterEqual(combined["action_accuracy"], 0.75)
        self.assertIn("limitations", results)


if __name__ == "__main__":
    unittest.main()
