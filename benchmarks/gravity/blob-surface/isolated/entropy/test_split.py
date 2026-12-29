"""Small analytic controls for the entropy interval on fixed mass transfers."""
import itertools
import math
import unittest

from split import GAMMA, TOL, bound, verdict


class Split(unittest.TestCase):
    def test_equal_specific_energy(self):
        for work in (-10., 10.):
            a = bound([1., 3.], [1., 7.], {(0, 1): work})
            optimum = (math.log(2.) + 3*math.log(6/7))/(GAMMA-1)
            self.assertAlmostEqual(a["lower"], optimum)
            self.assertAlmostEqual(a["upper"], optimum)
            self.assertGreater(a["sweeps"][0]["upper"], optimum)
            self.assertAlmostEqual(a["sweeps"][1]["gap"], 0.)

    def test_capacity(self):
        a = bound([1., 2.], [5., 1.], {(0, 1): -.5})
        gain = (math.log(4.75/5)+2*math.log(1.25))/(GAMMA-1)
        self.assertAlmostEqual(a["lower"], gain)
        self.assertAlmostEqual(a["upper"], gain)
        self.assertEqual(a["capacity"], .25)
        self.assertEqual(a, bound([1., 2.], [5., 1.], {(0, 1): .5}))

    def test_disconnected(self):
        for f in ({}, {(0, 1): 0.}, {(0, 1): 1.}):
            a = bound([2., 1., 1.], [6., 3., 1.], f)
            self.assertEqual((a["lower"], a["upper"]), (0., 0.))
            self.assertTrue(all(row["minimum_energy"] == 1. for row in a["sweeps"]))

    def test_coupled_faces(self):
        mass, u = [1., 3., 2.], [1., 1., 3.]
        a = bound(mass, u, {(0, 1): -1., (1, 2): 3.})
        # The unconstrained optimum at equal specific energy is feasible.
        best = math.fsum(m*math.log(m*5/(6*e)) for m, e in zip(mass, u))/(GAMMA-1)
        self.assertTrue(a["lower"] <= best+TOL <= a["upper"]+2*TOL)
        self.assertEqual(len(a["sweeps"]), 5)
        for now in a["sweeps"]:
            self.assertAlmostEqual(now["energy_residual"], 0.)
            self.assertLessEqual(now["gain"], best+TOL)
            for x, y in itertools.product((-.5, 0., .5), (-1.5, 0., 1.5)):
                tested = [1+x, 1-x+y, 3-y]
                if min(tested) > 0:
                    value = math.fsum(m*math.log(v/e) for m, v, e in zip(mass, tested, u))/(GAMMA-1)
                    self.assertLessEqual(value, now["upper"]+TOL)

    def test_invalid_inputs(self):
        for bad in ([0., 1.], [-1., 1.], [math.nan, 1.], [1.], []):
            with self.assertRaises(ValueError):
                bound([1., 1.], bad, {})
            with self.assertRaises(ValueError):
                bound(bad, [1., 1.], {})
        for edge in ({(0, 0): 1.}, {(1, 0): 1.}, {(0, 2): 1.}, {(0, 1): math.inf}):
            with self.assertRaises(ValueError):
                bound([1., 1.], [1., 1.], edge)

    def test_guard(self):
        self.assertEqual(verdict(-1., -2*TOL), "excluded")
        self.assertEqual(verdict(2*TOL, 1.), "feasible")
        for a, b in ((-1., -TOL), (TOL, 1.), (-1., 1.)):
            self.assertEqual(verdict(a, b), "unresolved")
        for a, b in ((1., -1.), (math.nan, 0.), (0., math.inf)):
            with self.assertRaises(ValueError):
                verdict(a, b)


if __name__ == "__main__":
    unittest.main()
