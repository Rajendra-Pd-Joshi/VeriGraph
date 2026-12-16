import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.adjudication import (
    apply_final_labels,
    import_labels,
    make_assignments,
    merge_labels,
    sheet_rows,
    write_assignment_sheet,
)
from verigraph.natural_conflicts import validate_adjudication


def case(cid, category="title_variant", split="train"):
    return {
        "case_id": cid,
        "category": category,
        "split": split,
        "predicate": "title",
        "subject_id": f"work:{cid}",
        "assertions": [
            {"source": "openalex", "literal_value": "A", "object_id": None,
             "object_name": None},
            {"source": "crossref", "literal_value": "B", "object_id": None,
             "object_name": None},
        ],
        "context": {},
        "adjudication": {"label": None, "adjudicator": None, "rationale": None},
    }


CASES = [case(f"natural:{i:03d}", category=["title_variant", "work_type_taxonomy"][i % 2])
         for i in range(20)]


def fill_sheet(path, labels):
    rows = list(csv.DictReader(io.StringIO(path.read_text())))
    for row in rows:
        if row["case_id"] in labels:
            row["label"], row["rationale"] = labels[row["case_id"]]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(buffer.getvalue())


class AssignmentTests(unittest.TestCase):
    def test_deterministic_balanced_stratified_overlap(self):
        plan = make_assignments(CASES, ["a", "b"], overlap_fraction=0.3)
        again = make_assignments(CASES, ["a", "b"], overlap_fraction=0.3)
        self.assertEqual(plan, again)
        # Every case has a primary; overlap is double-labelled by someone else.
        self.assertEqual(len(plan["primary"]), 20)
        for cid, second in plan["secondary"].items():
            self.assertNotEqual(second, plan["primary"][cid])
        # Stratified: both categories contribute overlap (3 of 10 each).
        self.assertEqual(plan["overlap_by_category"],
                         {"title_variant": 3, "work_type_taxonomy": 3})
        self.assertLessEqual(abs(plan["load"]["a"] - plan["load"]["b"]), 2)

    def test_overlap_requires_two_adjudicators(self):
        with self.assertRaises(ValueError):
            make_assignments(CASES, ["a"], overlap_fraction=0.3)
        plan = make_assignments(CASES, ["a"], overlap_fraction=0.0)
        self.assertEqual(plan["overlap_cases"], 0)

    def test_sheet_is_blind_and_blank(self):
        rows = sheet_rows(CASES, ["natural:000"], "a")
        self.assertEqual(rows[0]["label"], "")
        self.assertIn("[openalex] A", rows[0]["assertions"])
        self.assertNotIn("prediction", json.dumps(rows).lower())


class ImportMergeTests(unittest.TestCase):
    def _sheets(self, tmp):
        plan = make_assignments(CASES, ["a", "b"], overlap_fraction=0.5)
        paths = {}
        for who in ("a", "b"):
            path = Path(tmp) / f"{who}.csv"
            write_assignment_sheet(CASES, plan["assignments"][who], who, path)
            paths[who] = path
        return plan, paths

    def test_import_rejects_bad_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, paths = self._sheets(tmp)
            fill_sheet(paths["a"], {
                "natural:000": ("bogus_label", ""),
                "natural:002": ("both_wrong", ""),  # rationale required
            })
            # Unknown case appended by hand.
            with paths["a"].open("a") as fh:
                fh.write("natural:zzz,title_variant,train,title,w,x,{},x,a,first_correct,\n")
            result = import_labels([paths["a"]], CASES)
            self.assertFalse(result["valid"])
            self.assertEqual(len(result["errors"]), 3)
            self.assertEqual(result["records"], [])

    def test_merge_agreement_consensus_and_disagreement_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan, paths = self._sheets(tmp)
            overlap = sorted(plan["secondary"])
            agree, disagree = overlap[0], overlap[1]
            for who in ("a", "b"):
                labels = {agree: ("both_acceptable", "")}
                labels[disagree] = (
                    ("first_correct", "") if who == "a" else ("second_correct", "")
                )
                fill_sheet(paths[who], labels)
            imported = import_labels([paths["a"], paths["b"]], CASES)
            self.assertTrue(imported["valid"], imported["errors"])
            merged = merge_labels(CASES, imported["records"])
            self.assertEqual(merged["final"][agree]["basis"], "consensus")
            self.assertNotIn(disagree, merged["final"])
            self.assertEqual(len(merged["disagreements_pending"]), 1)
            self.assertFalse(merged["accuracy_claimable"])
            overall = merged["agreement_overall"]
            self.assertEqual(overall["double_labelled"], 2)
            self.assertEqual(overall["observed_agreement"], 0.5)
            self.assertEqual(len(merged["confusion_pairs"]), 1)

    def test_resolution_and_finalize_contested(self):
        records = [
            {"case_id": "natural:000", "adjudicator": "a",
             "label": "first_correct", "rationale": ""},
            {"case_id": "natural:000", "adjudicator": "b",
             "label": "second_correct", "rationale": ""},
        ]
        resolved = merge_labels(
            CASES, records,
            resolutions={"natural:000": {"label": "contested",
                                         "resolver": "c",
                                         "rationale": "both dates real"}},
        )
        self.assertEqual(resolved["final"]["natural:000"]["basis"], "resolved")
        finalized = merge_labels(
            CASES, records, finalize_unresolved_as_contested=True
        )
        self.assertEqual(finalized["final"]["natural:000"]["label"], "contested")
        self.assertEqual(finalized["final"]["natural:000"]["basis"],
                         "unresolved_after_discussion")

    def test_zero_labels_means_no_accuracy(self):
        merged = merge_labels(CASES, [])
        self.assertEqual(merged["final_labelled"], 0)
        self.assertFalse(merged["accuracy_claimable"])
        self.assertIsNone(merged["agreement_overall"]["kappa"])

    def test_applied_labels_validate(self):
        records = [{"case_id": "natural:001", "adjudicator": "a",
                    "label": "both_wrong", "rationale": "correct value is C"}]
        labelled = apply_final_labels(CASES, merge_labels(CASES, records))
        check = validate_adjudication(labelled)
        self.assertTrue(check["valid"], check["errors"])
        self.assertEqual(check["labels"]["both_wrong"], 1)
        self.assertEqual(check["labels"]["unlabelled"], 19)


if __name__ == "__main__":
    unittest.main()
