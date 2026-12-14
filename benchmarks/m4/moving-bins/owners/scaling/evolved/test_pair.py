"""Damage checks for comparing fields on switching moving boxes."""
import unittest

import numpy as np

from boxes import BOOST
from pair import compare
from replay import END
from test_boxes import exact_record


class PairChecks(unittest.TestCase):
    def setUp(self):
        boost = np.array([exact_record(8, i*END/4) for i in range(5)]).reshape(5, 512, 26)
        rest = boost.copy()
        for i, row in enumerate(rest):
            row[:, 1:7] -= np.tile(BOOST, 2)*i*END/4
            row[:, 9:12] -= row[:, 8:9]*BOOST
            row[:, 12] = .66*row[:, 8]
            boost[i, :, 12] = (row[:, 12]+row[:, 9:12] @ BOOST+
                               .5*row[:, 8]*np.dot(BOOST, BOOST))
        self.boost, self.rest = boost, rest

    def test_return_energy_and_momentum(self):
        summary = compare(self.rest, self.boost, 8, kind="boost")
        self.assertLess(max(summary["peak"].values()), 1e-14)
        self.assertEqual(summary["field_rms"], [0.]*5)
        for column in (1, 5, 7, 8, 10, 12, 13, 16):
            raw = self.boost.copy()
            raw[2, 9, column] += 1e-5
            with self.subTest(column=column), self.assertRaises(ValueError):
                compare(self.rest, raw, 8, kind="boost")

    def test_step_difference_has_no_field_acceptance_cut(self):
        changed = self.rest.copy()
        changed[-1, :, 14] += 1e-4
        report = compare(self.rest, changed, 8, kind="timesteps")
        self.assertAlmostEqual(report["field_rms"][-1], 1e-4, delta=1e-15)
        with self.assertRaisesRegex(ValueError, "magnetic"):
            compare(self.rest, changed, 8, kind="release")
        changed[-1, 0, 0] += 1
        with self.assertRaisesRegex(ValueError, "identity"):
            compare(self.rest, changed, 8, kind="timesteps")


if __name__ == "__main__":
    unittest.main()
