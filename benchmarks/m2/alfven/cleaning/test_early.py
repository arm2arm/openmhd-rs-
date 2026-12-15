"""Replay the two-build prefix and try substituted parents and chart transitions."""
from copy import deepcopy
import gzip
import json
import unittest

from early import CHANGE, DEFAULT, case_for, check_parent, manifest, sha
from chain import summary
from prefix import measure, recorder_digest


class EarlyInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.frames = manifest()
        cls.change = json.loads(CHANGE.read_bytes())

    def test_inventory(self):
        rows = [r for frame in self.cases.values() for r in frame.values()]
        self.assertEqual(len({r["job"] for r in rows}), 216)
        self.assertEqual([r["window"] for r in rows if r["parent"] is None], [1]*6)
        for label in self.frames:
            for n in range(2, 37):
                a, b = self.cases[n-1][label]["checkpoint"], self.cases[n][label]["parent"]
                self.assertEqual(a == b, n != 10)
        self.assertEqual(self.cases[1]["travelling-2"]["job"], "736")
        self.assertEqual(self.cases[32]["standing-2"]["job"], "1483")

    def test_transition(self):
        label = "standing-1"
        for key in ("old_source", "source", "prior_review", "old_checkpoint"):
            record = deepcopy(self.change)
            record["native_preflight"]["parents"][label][key] = "x"
            with self.subTest(key=key), self.assertRaises(ValueError):
                case_for(self.frames[label], label, 10, record)
        with self.assertRaises(ValueError):
            case_for(self.frames[label], "standing-2", 10, self.change)

    def test_round_trip_anchor(self):
        label = "travelling-2"
        file = DEFAULT.parent/"b01-origins-w40-20261215"/(label+".bin.gz")
        data = gzip.decompress(file.read_bytes())[:82500]
        self.assertEqual(sha(data), self.cases[36][label]["checkpoint"])
        example = dict(window=37, parent=sha(data))
        check_parent(data, data, example)
        with self.assertRaises(ValueError):
            check_parent(data, data[:-1], example)
        with self.assertRaises(ValueError):
            check_parent(data, data, self.cases[10][label])

    def test_independent_recorder_hash(self):
        for label in self.frames:
            original = gzip.decompress((DEFAULT/(label+".bin.gz")).read_bytes())
            proof = json.loads(gzip.decompress((DEFAULT/"current"/(label+".json.gz")).read_bytes()))
            output = gzip.decompress((DEFAULT.parent/"b01-origins-w40-20261215"/(label+".bin.gz")).read_bytes())
            for key, body in (("parent", original), ("checkpoint", output[:82500])):
                with self.subTest(label=label, key=key):
                    digest = recorder_digest(body, self.cases[36][label][key])
                    self.assertEqual(digest, proof["record"]["hashes"][key])
                    with self.assertRaises(ValueError):
                        recorder_digest(body, digest)
                    changed = body[:256] + bytes([body[256] ^ 1]) + body[257:]
                    with self.assertRaises(ValueError):
                        recorder_digest(changed, sha(changed))

    def test_segment_excludes_change_and_anchor(self):
        for n in (1, 9, 36, 37, 10.0, False):
            with self.subTest(n=n), self.assertRaises(ValueError):
                measure(DEFAULT, DEFAULT, n)
        for data in ({"11": self.cases[10]}, {"10": {"standing-1": {}}}):
            with self.assertRaises(ValueError):
                summary(data, 10, 10)

    def test_reject_broken_native_parent(self):
        label = "standing-0"
        for key in ("parent_checkpoint", "parent_review"):
            frame = deepcopy(self.frames[label])
            frame["windows"][32][key] = "x"
            with self.subTest(key=key), self.assertRaises(ValueError):
                case_for(frame, label, 33, self.change)


if __name__ == "__main__":
    unittest.main()
