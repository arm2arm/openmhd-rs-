"""Analytic checks for the post hoc quadrature comparison."""
import math
import unittest

import sampling as s


def fixture(blend=.0001125):
    rows = []
    for i in range(97):
        t = i/16
        rows.append(dict(t=t, pressure=.045, reynolds=.003, maxwell=0., gravity=-.003,
                         viscous=.0015, kinetic=.00045*t, magnetic=0., potential=-.01,
                         cooled=.00225*t, blend_work=blend*t))
    prior = dict(start=0., end=6., storage=.00045, cooling=.00225, blend_over_cooling=blend/.00225,
                 pressure=.045, reynolds=.003, maxwell=0., gravity=-.003, viscous=.0015,
                 shear_power=.00225, cooling_law=.00225, residual=.00045,
                 residual_over_cooling=.2, passed=False)
    return rows, prior


class Sampling(unittest.TestCase):
    def test_polynomial(self):
        for n in (8, 16):
            cubic = [(i/n)**3 for i in range(n+1)]
            self.assertAlmostEqual(s.average(cubic, True), .25)
            self.assertAlmostEqual(s.average(cubic, False), .25+1/(4*n*n))
        for bad in ([1.], [1., 2.], [0., math.nan, 0.]):
            with self.assertRaises(ValueError):
                s.average(bad, True)

    def test_storage_and_blend(self):
        rows, prior = fixture()
        w = s.compare(rows, 2., prior)
        self.assertAlmostEqual(w["blend_work"], .000675)
        self.assertAlmostEqual(w["blend_rate"], .0001125)
        self.assertAlmostEqual(w["storage"], .00045)
        self.assertEqual(set(w["quadrature"]), {"trapezoid_16", "trapezoid_8", "simpson_16", "simpson_8"})
        for q in w["quadrature"].values():
            self.assertAlmostEqual(q["pressure_error"], 0.)
            self.assertAlmostEqual(q["residual_over_cooling"], .2)
            self.assertAlmostEqual(q["residual_less_blend_over_cooling"], .15)
            self.assertAlmostEqual(q["gravity"], -.003)

    def test_sampling_clock(self):
        rows, prior = fixture()
        for bad in (rows[:-1], rows[::2], [*rows[:5], rows[4], *rows[6:]],
                    [*rows[:-1], dict(rows[-1], cooled=0.)]):
            with self.assertRaises(ValueError):
                s.compare(bad, 2., prior)
        # Odd samples are invisible to the half-rate rules.
        for r in rows[1::2]:
            r["pressure"] += .009
            r["reynolds"] += .001
        prior.update(pressure=.0495, cooling_law=.002475, reynolds=.0035, shear_power=.003,
                     residual=-.0003, residual_over_cooling=-.0003/.00225)
        w = s.compare(rows, 2., prior)
        self.assertEqual(w["failed_limits"], ["pressure", "energy"])
        qs = w["quadrature"]
        self.assertAlmostEqual(qs["simpson_16"]["pressure"], .051)
        self.assertAlmostEqual(qs["trapezoid_8"]["pressure"], .045)
        self.assertAlmostEqual(qs["simpson_8"]["residual"], .00045)
        self.assertAlmostEqual(qs["trapezoid_16"]["residual"], -.0003)

    def test_archived_decision(self):
        rows, prior = fixture(.00045)
        w = s.compare(rows, 2., prior)
        self.assertFalse(w["registered_passed"])
        self.assertEqual(w["failed_limits"], ["energy"])
        for q in w["quadrature"].values():
            self.assertAlmostEqual(q["residual_less_blend"], 0.)
            self.assertNotIn("passed", q)
        for changes in (dict(passed=True), dict(pressure=.04), dict(residual=0.), dict(blend_over_cooling=-.2)):
            with self.assertRaises(ValueError):
                s.compare(rows, 2., {**prior, **changes})


if __name__ == "__main__":
    unittest.main()
