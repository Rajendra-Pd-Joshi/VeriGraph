import unittest

from verigraph.corruption import split_for


class CorruptionTests(unittest.TestCase):
    def test_split_is_deterministic(self) -> None:
        self.assertEqual(split_for("https://openalex.org/W1"), split_for("https://openalex.org/W1"))
        self.assertIn(split_for("https://openalex.org/W1"), {"train", "validation", "test"})


if __name__ == "__main__":
    unittest.main()
