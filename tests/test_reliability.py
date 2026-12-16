import unittest

from verigraph.ablations import stress_cases
from verigraph.reliability import (
    corroborate,
    reliability_aware,
    run_reliability,
    scenario_cases,
    source_reliability,
)


def duplicate_case(evidence_id="https://openalex.org/A123"):
    return {
        "case_id": "dup",
        "case_type": "duplicate_researcher",
        "split": "test",
        "work": {
            "entity_id": "https://openalex.org/W1",
            "authors": [
                {
                    "entity_id": "https://openalex.org/A123",
                    "name": "Right Author",
                    "identifiers": {"orcid": "https://orcid.org/0000-0002-1825-0097"},
                }
            ],
            "venues": [],
            "doi": "10.1000/right",
            "publication_year": "2024",
        },
        "corrupted_assertion": {
            "predicate": "authored_by",
            "object_id": "https://openalex.org/A123#duplicate",
            "object_name": "Right Author",
        },
        "expected_repair": {
            "action": "merge",
            "target_id": "https://openalex.org/A123",
        },
        "evidence": [
            {
                "type": "same_name_and_work",
                "researcher": {
                    "entity_id": evidence_id,
                    "name": "Right Author",
                    "identifiers": {
                        "orcid": "https://orcid.org/0000-0002-1825-0097"
                    },
                },
            }
        ],
    }


def affiliation_case(institution_id="https://ror.org/05ghs6f64"):
    return {
        "case_id": "aff",
        "case_type": "wrong_affiliation",
        "split": "test",
        "work": {
            "entity_id": "https://openalex.org/W1",
            "authors": [
                {"entity_id": "https://openalex.org/A123", "name": "Right Author"}
            ],
            "venues": [],
            "doi": "10.1000/right",
            "publication_year": "2024",
        },
        "corrupted_assertion": {
            "predicate": "affiliated_with",
            "object_id": "https://ror.org/05bgf9v38",
            "object_name": "Wrong Institute",
        },
        "expected_repair": {"action": "replace", "target_id": "https://ror.org/05ghs6f64"},
        "evidence": [
            {
                "type": "original_affiliation",
                "institution": {"entity_id": institution_id, "name": "Right Institute"},
                "researcher": {
                    "entity_id": "https://openalex.org/A123",
                    "name": "Right Author",
                },
            }
        ],
    }


class ReliabilityTests(unittest.TestCase):
    def test_corroborated_evidence_is_accepted(self) -> None:
        assessment = corroborate(duplicate_case())
        self.assertEqual(assessment["decision"], "accept")
        proposal = reliability_aware(duplicate_case())
        self.assertEqual(proposal["target_id"], "https://openalex.org/A123")
        self.assertEqual(proposal["route"], "auto")

    def test_misleading_evidence_falls_back_to_work_context(self) -> None:
        case = duplicate_case("https://openalex.org/A123#duplicate#decoy")
        assessment = corroborate(case)
        self.assertEqual(assessment["decision"], "conflict")
        proposal = reliability_aware(case)
        self.assertEqual(proposal["reliability_decision"], "fallback")
        self.assertEqual(proposal["target_id"], "https://openalex.org/A123")
        self.assertEqual(proposal["route"], "human")

    def test_endorsing_corrupted_value_is_a_conflict(self) -> None:
        case = affiliation_case("https://ror.org/05bgf9v38")
        assessment = corroborate(case)
        self.assertTrue(assessment["signals"]["endorses_corrupted"])
        self.assertEqual(assessment["decision"], "conflict")
        proposal = reliability_aware(case)
        self.assertEqual(proposal["action"], "no_change")
        self.assertEqual(proposal["route"], "human")
        # Without the endorsement check the same evidence is trusted.
        unchecked = reliability_aware(case, use_endorsement=False)
        self.assertEqual(unchecked["target_id"], "https://ror.org/05bgf9v38")

    def test_prior_only_cannot_detect_misleading_evidence(self) -> None:
        case = duplicate_case("https://openalex.org/A999")
        proposal = reliability_aware(case, prior_only=True)
        self.assertEqual(proposal["target_id"], "https://openalex.org/A999")
        self.assertEqual(proposal["route"], "auto")

    def test_no_evidence_routes_work_proposal_to_human(self) -> None:
        case = duplicate_case()
        case["evidence"] = []
        proposal = reliability_aware(case)
        self.assertEqual(proposal["reliability_decision"], "no_evidence_routed")
        self.assertEqual(proposal["target_id"], "https://openalex.org/A123")
        self.assertEqual(proposal["route"], "human")

    def test_noncanonical_identifier_never_auto_accepts(self) -> None:
        # Decoy fabricated consistently into both context and evidence:
        # corroboration passes, but the fragment identifier caps routing.
        case = duplicate_case("https://openalex.org/A123#decoy")
        case["work"]["authors"].insert(
            0,
            {
                "entity_id": "https://openalex.org/A123#decoy",
                "name": "Right Author",
                "identifiers": {},
            },
        )
        proposal = reliability_aware(case)
        self.assertEqual(proposal["route"], "human")

    def test_empty_evidence_claim_is_not_trusted(self) -> None:
        case = duplicate_case()
        case["evidence"] = [{"type": "same_name_and_work", "researcher": {}}]
        assessment = corroborate(case)
        self.assertFalse(assessment["claim_present"])
        self.assertEqual(assessment["decision"], "conflict")

    def test_source_reliability_shrinks_small_samples(self) -> None:
        thin = source_reliability(3, 0)
        thick = source_reliability(300, 0)
        self.assertLess(thin["posterior_mean"], thick["posterior_mean"])
        self.assertLess(thin["wilson_lower_95"], thick["wilson_lower_95"])
        self.assertEqual(source_reliability(0, 0)["wilson_lower_95"], 0.0)
        with self.assertRaises(ValueError):
            source_reliability(-1, 0)

    def test_run_reliability_covers_all_scenarios(self) -> None:
        cases = [duplicate_case(), affiliation_case()]
        results = run_reliability(cases)
        self.assertEqual(
            set(results["scenarios"]),
            {
                "clean",
                "ambiguous_context",
                "evidence_dropout",
                "misleading_evidence",
                "combined_ambiguous_misleading",
            },
        )
        misleading = results["scenarios"]["misleading_evidence"]["methods"]
        self.assertEqual(
            misleading["reliability_aware"]["human_routing_rate"], 1.0
        )
        self.assertIsNone(misleading["reliability_aware"]["auto_harmful_rate"])
        with self.assertRaises(ValueError):
            run_reliability([])
        with self.assertRaises(ValueError):
            scenario_cases(cases, "unknown")
        # Stress transforms used here preserve expected repairs.
        transformed = stress_cases(cases, "misleading_evidence")
        self.assertEqual(transformed[0]["expected_repair"], cases[0]["expected_repair"])


if __name__ == "__main__":
    unittest.main()
