"""Analytic controls for the finite-window stress decomposition."""
import unittest

import drift


def unit(i, p=1.):
    return dict(start=i, end=i+1, pressure=p, q=2., alpha=1/(90*p), reynolds=1/30,
                gravity=0., viscous=0., maxwell=0., cooling=p/20, storage=(1-p)/20,
                residual=0.)


class Drift(unittest.TestCase):
    def test_constant_stress(self):
        rows = [unit(i) for i in range(6)]
        mean = drift.average(rows, 2.)
        self.assertAlmostEqual(mean["weighted"], 1/90)
        self.assertAlmostEqual(mean["prediction"], 1/90)
        self.assertAlmostEqual(drift.average(rows, 5/3)["prediction"], .02)
        result = drift.segment(rows, dict(mean, start=0, end=6), 2.)
        self.assertAlmostEqual(result["fractional_difference"], 0.)
        self.assertTrue(all(x == 0. for x in result["changes"].values()))

    def test_pressure_weighting(self):
        rows = [unit(i, 1. if i < 3 else 3.) for i in range(6)]
        full = dict(drift.average(rows, 2.), start=0, end=6)
        result = drift.segment(rows, full, 2.)
        self.assertAlmostEqual(full["weighted"], 1/180)
        self.assertAlmostEqual(full["alpha"], 1/135)
        self.assertAlmostEqual(result["changes"]["pressure"], 1.)
        self.assertAlmostEqual(result["changes"]["weighted"], -2/3)
        self.assertAlmostEqual(result["contributions"]["storage"], -.5)
        with self.assertRaises(ValueError):
            drift.segment(rows, dict(full, weighted=full["alpha"]), 2.)

    def test_signed_contributions(self):
        rows = [dict(unit(i), cooling=.051, storage=.01, residual=.011) for i in range(6, 12)]
        full = dict(drift.average(rows, 2.), start=6, end=12)
        parts = drift.segment(rows, full, 2.)["contributions"]
        for key, value in (("storage", .2), ("residual", -.22), ("cooling", .02)):
            self.assertAlmostEqual(parts[key], value)
        rows[-1]["residual"] *= -1
        with self.assertRaises(ValueError):
            drift.average(rows, 2.)

    def test_disjoint_intervals(self):
        rows = [unit(i) for i in range(6)]
        for invalid in (rows[:-1], rows[::-1], rows[:3]*2, rows[1:]+[dict(unit(6), pressure=float("nan"))]):
            with self.assertRaises(ValueError):
                drift.average(invalid, 2.)
        with self.assertRaises(ValueError):
            drift.reduce_cases(dict(through=18, cases={}))


if __name__ == "__main__":
    unittest.main()
