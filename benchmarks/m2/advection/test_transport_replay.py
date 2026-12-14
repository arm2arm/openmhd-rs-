"""Regression checks for the archived F02 reductions. Uses only the standard library."""
from copy import deepcopy
import hashlib
import io
import tarfile
import unittest

import replay_characteristic as replay


def tar_bytes(names):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 1
            archive.addfile(info, io.BytesIO(b"x"))
    return buf.getvalue()


class ManifestTests(unittest.TestCase):
    def test_incomplete_duplicate_or_unknown_member(self):
        record = {"bytes": 1, "sha256": hashlib.sha256(b"x").hexdigest()}
        for names in ([], ["item", "item"], ["extra"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                replay.members(tar_bytes(names), {"item": record})

    def test_corrupt_content_with_unchanged_size(self):
        record = {"bytes": 1, "sha256": hashlib.sha256(b"y").hexdigest()}
        with self.assertRaisesRegex(ValueError, "item"):
            replay.members(tar_bytes(["item"]), {"item": record})


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qualification, cls.cases, cls.ladders = replay.read_evidence()

    def setUp(self):
        self.row = deepcopy(self.ladders["f02-comoving-fresh-a-sphere"])

    def reduce(self, cases=None):
        replay.reduce_family(self.row, self.cases if cases is None else cases,
                             "comoving", "fresh-a", "sphere")

    def test_whole_campaign(self):
        result = replay.verify(self.qualification, self.cases, self.ladders)
        self.assertEqual((result["cases"], result["ladders"], result["strict_tube_decreases"]),
                         (144, 48, 72))
        self.assertFalse(result["m2c_qualified"])

    def test_swapped_review(self):
        levels = self.row["selection"]["levels"]
        levels["8"]["review"] = levels["16"]["review"]
        with self.assertRaisesRegex(ValueError, "workflow identity"):
            self.reduce()

    def test_changed_source(self):
        self.row["selection"]["lineage"]["source"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "source"):
            self.reduce()

    def test_copied_ladder(self):
        altered = dict(self.ladders)
        altered["f02-deforming-original-sphere"] = altered["f02-fixed-original-sphere"]
        with self.assertRaisesRegex(ValueError, "workflow identity"):
            replay.verify(self.qualification, self.cases, altered)

    def test_drift_even_if_report_says_pass(self):
        cases = dict(self.cases)
        key = "comoving-fresh-a-sphere-n8"
        ids, case, measured = cases[key]
        cases[key] = (ids, case, dict(measured, max_discrete_b_change=1.01e-10))
        self.row["component_drifts"][0][1] = 1.01e-10
        with self.assertRaisesRegex(ValueError, "drift"):
            self.reduce(cases)

    def test_incorrect_or_truncated_order(self):
        for pair in ([0, 0], [], self.row["trend"]["order_interval"][:1]):
            self.row["trend"]["order_interval"] = pair
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "order"):
                self.reduce()

    def test_incorrect_decrease(self):
        self.row["trend"]["adjacent_errors_strictly_decrease"][0] = False
        with self.assertRaisesRegex(ValueError, "decreases"):
            self.reduce()

    def test_touching_tube_intervals_fail(self):
        with self.assertRaisesRegex(ValueError, "strict tube"):
            replay.trend([[4, 5], [2, 4], [1, 1]], False)

    def test_sphere_uses_conservative_bound(self):
        with self.assertRaisesRegex(ValueError, "sphere order"):
            replay.trend([[8, 64], [3, 5], [1, 1]], True)

    def test_malformed_interval(self):
        with self.assertRaisesRegex(ValueError, "intervals"):
            replay.trend([[4, 5], [3, 2], [1, 1]], False)


if __name__ == "__main__":
    unittest.main()
