"""Adversarial checks on the periodic force comparison and its 8³ decision."""
from copy import deepcopy
import unittest

from verify import read_archive, score, verify


class FrozenComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read_archive()

    def setUp(self):
        self.tested = deepcopy(self.rows)

    def rejected(self):
        with self.assertRaises(ValueError):
            verify(self.tested, self.rows)

    def test_incomplete(self):
        del self.tested["16-centroid"]
        self.rejected()

    def test_pair_error_changes_decision(self):
        self.tested["8-pairs"]["pairs"]["0.375"]["mean"]["relative_rms"] = 1.
        self.assertFalse(score(self.tested)["passed"])
        self.rejected()

    def test_frame_changes_decision(self):
        row = self.tested["8-volume"]["platforms"]["reana"]
        row["methods"]["mean"]["relative_rms"][1] = 1.
        self.assertFalse(score(self.tested)["passed"])
        self.rejected()

    def test_signed_energy(self):
        row = self.tested["32-centroid"]["platforms"]["slurm"]
        row["methods"]["tree_tsc"]["energy_error"] *= -1
        self.rejected()

    def test_tiny_work(self):
        row = self.tested["8-volume"]["platforms"]["reana"]
        row["methods"]["mean"]["defects"][0] = 0.
        self.rejected()

    def test_invalid_float(self):
        self.tested["64-pairs"]["checks"]["net_force"] = float("nan")
        self.rejected()


if __name__ == "__main__":
    unittest.main()
