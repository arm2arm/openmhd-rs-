"""Replay both geometry sizes across all rank counts from anonymized rank data."""
import json
from pathlib import Path
import unittest

from geometry_sample import SOURCE, sha, summarize, verify

HERE = Path(__file__).resolve().parent
REFERENCE = (HERE / "../../../../../../tests/reference/m3_lloyd_scaling").resolve() / SOURCE[:10]


class Scaling(unittest.TestCase):
    def setUp(self):
        path = REFERENCE/"matrix.json"
        self.assertEqual(sha(path), "6e89bdfee8f11296ee4a0867841083edf9fa148430b2fca5b26d6273d7828a81")
        self.raw = json.loads(path.read_bytes())
        self.rows = self.raw["records"]
        self.row = next(r for r in self.rows if r["side"] == 16 and r["ranks"] == 8)

    def test_paired_results(self):
        self.assertEqual(self.raw["features"], ["large-geometry-budget"])
        self.assertEqual(self.raw["runner"], "68542bffaa518dd8e34789b5ee0c56bd8b97edcb")
        self.assertEqual(self.raw["launch"], sha(HERE/"geometry_sample.sh"))
        self.assertEqual(self.row["verifier"], sha(HERE/"geometry_sample.py"))
        self.assertEqual(self.raw["summary"], summarize(self.rows))

    def test_missing_copy_and_extra_byte(self):
        entry = self.row["pairs"][1]["local"][1]
        for field in ("cells", "bytes", "owned", "body", "total"):
            entry[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(self.row)
            entry[field] -= 1

    def test_changed_rank_result(self):
        for pair in self.row["pairs"]:
            for mode in pair.values():
                for rank in mode:
                    rank["digest"] = "0"*64
        with self.assertRaisesRegex(ValueError, "across layouts"):
            summarize(self.rows)

    def test_different_placement(self):
        rows = self.row["pairs"][0]["local"]
        rows[1]["cpus"] = rows[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "binding"):
            verify(self.row)


if __name__ == "__main__":
    unittest.main()
