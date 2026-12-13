"""Exercise the failure stops of the compact 64³ event archive."""
from copy import deepcopy
import gzip
import json
import unittest

from review_prefix import ARCHIVE, review


class PrefixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(gzip.decompress(ARCHIVE.read_bytes()))

    def test_published_prefixes(self):
        for frame in ("fixed", "rigid-rest"):
            with self.subTest(frame=frame):
                result = review(frame, self.data[frame])
                self.assertEqual(result["through_event"], 528)
                self.assertEqual(result["mixed_intervals"], 132)

    def test_changed_evidence(self):
        for frame, base in self.data.items():
            for which in ("pending", "series", "chart", "limit", "parent", "budget"):
                with self.subTest(frame=frame, change=which):
                    row = deepcopy(base)
                    if which == "pending":
                        row["preflight"]["pending_after_2"] = 0
                    elif which == "series":
                        row["logs"]["resumed.trace"] += " "
                    elif which == "chart":
                        row["preflight"]["config"]["frame"] = "bad"
                    elif which == "limit":
                        row["reference"]["global_ct"]["spectrum"]["limit"] = 1.
                    elif which == "parent":
                        row["segment"]["parent"] = "-"
                    elif which == "budget":
                        row["segment"]["metrics"]["budget"] = 0.
                    with self.assertRaises(ValueError):
                        review(frame, row)


if __name__ == "__main__":
    unittest.main()
