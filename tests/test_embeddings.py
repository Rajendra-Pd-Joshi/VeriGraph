import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from verigraph.embeddings import (  # noqa: E402
    EMBEDDING_DIMENSION,
    MODEL_NAME,
    cosine,
    embedding_manifest,
    embedding_rows,
    encode_entity,
    encode_text,
    entity_text,
    evaluate_retrieval,
    normalize_text,
)
from verigraph.postgres import validate_embedding  # noqa: E402


class EmbeddingTests(unittest.TestCase):
    def test_dimension_norm_and_determinism(self):
        first = encode_entity("Researcher", "Esteban Zimányi")
        second = encode_entity("Researcher", "Esteban Zimányi")
        self.assertEqual(first, second)
        self.assertEqual(len(first), EMBEDDING_DIMENSION)
        self.assertAlmostEqual(cosine(first, first), 1.0, places=12)
        self.assertEqual(len(validate_embedding(first)), EMBEDDING_DIMENSION)

    def test_unicode_and_name_variant_similarity(self):
        self.assertEqual(normalize_text("Esteban Zimányi"), "esteban zimanyi")
        variant = cosine(
            encode_entity("Researcher", "Wa'el Musa Hadi"),
            encode_entity("Researcher", "Wael Hadi"),
        )
        unrelated = cosine(
            encode_entity("Researcher", "Wa'el Musa Hadi"),
            encode_entity("Researcher", "Marie Curie"),
        )
        self.assertGreater(variant, unrelated)

    def test_entity_text_excludes_identifiers(self):
        text = entity_text("Researcher", "Ada Lovelace")
        self.assertEqual(text, "Researcher | Ada Lovelace")
        self.assertNotIn("orcid", text.casefold())

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            encode_text(" | ")

    def test_embedding_rows_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph.sqlite"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE entities (entity_id TEXT, entity_type TEXT, canonical_name TEXT)"
            )
            connection.executemany(
                "INSERT INTO entities VALUES (?, ?, ?)",
                [
                    ("r:1", "Researcher", "Ada Lovelace"),
                    ("r:2", "Researcher", None),
                    ("v:1", "Venue", "Journal of Data"),
                ],
            )
            connection.commit()
            connection.close()
            rows = embedding_rows(path)
            manifest = embedding_manifest(rows)
            self.assertEqual([row["entity_id"] for row in rows], ["r:1", "v:1"])
            self.assertTrue(all(row["model"] == MODEL_NAME for row in rows))
            self.assertEqual(manifest["rows"], 2)
            self.assertFalse(manifest["pretrained"])

    def test_retrieval_excludes_contested_and_query_entity(self):
        proposals = [
            {
                "tier": "merge_proposal_variant_name",
                "name_compatibility": "variant",
                "entity_types": ["Researcher"],
                "entity_ids": ["r:1", "r:2"],
                "names": ["Wa'el Musa Hadi", "Wael Hadi"],
            },
            {
                "tier": "merge_proposal",
                "name_compatibility": "exact",
                "entity_types": ["Researcher"],
                "entity_ids": ["r:3", "r:4"],
                "names": ["Ada Lovelace", "Ada Lovelace"],
            },
            {
                "tier": "contested_identity",
                "name_compatibility": "incompatible",
                "entity_types": ["Researcher"],
                "entity_ids": ["r:5", "r:6"],
                "names": ["Binru Zhao", "Xiangwei Zhao"],
            },
        ]
        results = evaluate_retrieval(proposals)
        self.assertEqual(results["candidate_pool_entities"], 4)
        self.assertEqual(results["excluded_contested_components"], 1)
        self.assertEqual(results["queries"]["natural_variant"], 2)
        self.assertEqual(results["queries"]["transformed_exact"], 2)
        self.assertEqual(
            results["tasks"]["natural_variant"]["all"]["lexical_hash_384"][
                "recall_at_1"
            ],
            1.0,
        )


if __name__ == "__main__":
    unittest.main()
