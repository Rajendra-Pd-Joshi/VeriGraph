import hashlib
import tempfile
import unittest
from pathlib import Path

from verigraph.entity_resolution import (
    audit_entity_resolution,
    canonical_doi,
    issn_checksum_valid,
    name_compatibility,
    normalize_name,
    orcid_checksum_valid,
    validate_identifier,
)
from verigraph.graph import GraphStore


def build_db(directory: str) -> Path:
    path = Path(directory) / "graph.sqlite"
    store = GraphStore(path)
    # Same researcher twice: OpenAlex id and ORCID id, variant name.
    store.add_entity(
        "https://openalex.org/A1", "Researcher", "Otto Lange",
        {"orcid": "https://orcid.org/0000-0003-3560-988X"},
    )
    store.add_entity(
        "https://orcid.org/0000-0003-3560-988X", "Researcher", "Otto A. Lange",
        {"orcid": "https://orcid.org/0000-0003-3560-988X"},
    )
    # Same work twice: ASCII vs U+2010 hyphen DOI (the Step 6.18 finding).
    store.add_entity("work:doi:10.1038/s42256-019-0055-y", "Work", "A Paper",
                     {"doi": "10.1038/s42256-019-0055-y"})
    store.add_entity("work:doi:10.1038/s42256‐019‐0055‐y", "Work", "A Paper",
                     {"doi": "10.1038/s42256‐019‐0055‐y"})
    # Funder alias pair sharing a Crossref funder DOI: contested, not merge.
    store.add_entity("funder:crossref:european-union", "Funder", "European Union",
                     {"doi": "10.13039/501100000780"})
    store.add_entity("funder:crossref:european-commission", "Funder",
                     "European Commission", {"doi": "10.13039/501100000780"})
    # Institution/Funder sharing a ROR id: role overlap, not duplication.
    store.add_entity("https://ror.org/037wpkx04", "Institution", "University of Minho",
                     {"ror": "https://ror.org/037wpkx04"})
    store.add_entity("funder:ror:037wpkx04", "Funder", "University of Minho",
                     {"ror": "https://ror.org/037wpkx04"})
    # Name-only collision with no shared identifier: counted, not proposed.
    store.add_entity("https://openalex.org/A2", "Researcher", "Wei Wang")
    store.add_entity("https://openalex.org/A3", "Researcher", "Wei Wang")
    # Broken ORCID checksum must never link two entities.
    store.add_entity("https://openalex.org/A4", "Researcher", "Bad Checksum",
                     {"orcid": "https://orcid.org/0000-0003-3560-9880"})
    store.add_entity("https://openalex.org/A5", "Researcher", "Bad Checksum",
                     {"orcid": "https://orcid.org/0000-0003-3560-9880"})
    store.add_assertion(
        subject_id="work:doi:10.1038/s42256-019-0055-y", predicate="authored_by",
        object_id="https://openalex.org/A1",
        source_record_id="source:crossref:1", activity_id="activity:ingest-crossref",
    )
    store.finish(
        snapshot_id="test",
        activities=[("activity:ingest-crossref", "ingest", "test",
                     "2026-12-16T00:00:00Z", {})],
        source_records=[("source:crossref:1", "crossref", "1", None,
                         "activity:ingest-crossref", "b" * 64)],
    )
    store.connection.close()
    return path


class CanonicalisationTests(unittest.TestCase):
    def test_doi_unicode_dash_and_prefix(self) -> None:
        self.assertEqual(
            canonical_doi("https://doi.org/10.1038/S42256‐019‐0055‐Y"),
            "10.1038/s42256-019-0055-y",
        )
        canonical, issues = validate_identifier("doi", "10.1038/s42256‐019‐0055‐y")
        self.assertEqual(canonical, "10.1038/s42256-019-0055-y")
        self.assertIn("unicode_dash", issues)

    def test_orcid_and_issn_checksums(self) -> None:
        self.assertTrue(orcid_checksum_valid("0000-0003-3560-988X"))
        self.assertFalse(orcid_checksum_valid("0000-0003-3560-9880"))
        self.assertTrue(issn_checksum_valid("1877-0509"))
        self.assertFalse(issn_checksum_valid("1877-0500"))
        _canonical, issues = validate_identifier("orcid", "0000-0003-3560-9880")
        self.assertIn("invalid_checksum", issues)

    def test_resolver_url_storage_is_canonical(self) -> None:
        _canonical, issues = validate_identifier(
            "ror", "https://ror.org/037wpkx04"
        )
        self.assertEqual(issues, [])

    def test_name_normalisation_and_compatibility(self) -> None:
        self.assertEqual(
            normalize_name("Astronomy &amp; Astrophysics"),
            normalize_name("Astronomy and Astrophysics"),
        )
        self.assertEqual(name_compatibility(["Otto Lange", "Otto A. Lange"]), "variant")
        self.assertEqual(name_compatibility(["Ada Lovelace", None]), "exact")
        self.assertEqual(name_compatibility([None, None]), "missing")
        self.assertEqual(
            name_compatibility(["European Union", "European Commission"]),
            "incompatible",
        )
        # Real variant forms seen in the store.
        self.assertEqual(
            name_compatibility(["James William Griffith", "James W Griffith"]),
            "variant",
        )
        self.assertEqual(name_compatibility(["Yi-nan Liu", "Yinan Liu"]), "variant")
        self.assertEqual(
            name_compatibility(["Zbysław Sońdka", "Zbyslaw Sondka"]), "exact"
        )
        # A shared ORCID with genuinely different names stays contested.
        self.assertEqual(
            name_compatibility(["Kostadin Damevski", "Yashasvi Jain"]),
            "incompatible",
        )
        self.assertEqual(
            name_compatibility(["Dieter Fensel", "Anna Fensel"]), "incompatible"
        )


class AuditTests(unittest.TestCase):
    def test_audit_tiers_and_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db = build_db(directory)
            before = hashlib.sha256(db.read_bytes()).hexdigest()
            report = audit_entity_resolution(db)
            self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)

            tiers = report["components_by_tier"]
            self.assertEqual(tiers.get("merge_proposal"), 1)  # the work pair
            self.assertEqual(tiers.get("merge_proposal_variant_name"), 1)  # researcher
            self.assertEqual(tiers.get("cross_type_role_overlap"), 1)
            self.assertNotIn("contested_identity", tiers)
            self.assertEqual(report["contested_funder_doi_groups"], 1)
            self.assertEqual(
                report["weak_name_only_groups_by_type"].get("Researcher"), 2
            )  # Wei Wang pair + bad-checksum pair (never linked)

            researcher = next(
                p for p in report["proposals"]
                if p["tier"] == "merge_proposal_variant_name"
            )
            self.assertEqual(
                researcher["recommended_survivor"], "https://openalex.org/A1"
            )
            self.assertEqual(report["entities_in_merge_proposals"], 4)
            self.assertGreaterEqual(
                report["assertions_touching_merge_proposals"], 1
            )
            self.assertEqual(
                report["identifier_quality"]["doi"]["unicode_dash"], 1
            )
            self.assertEqual(
                report["identifier_quality"]["orcid"]["invalid_checksum"], 2
            )


if __name__ == "__main__":
    unittest.main()
