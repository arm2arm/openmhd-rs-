"""Independent checks for the static Voronoi curl comparison."""

import math
import unittest
from fractions import Fraction

import numpy as np

from measure import DIVERGENCES, assess, stokes
from reference import K, cube_prediction, extensions, phasor, polygons, truncated


class Checks(unittest.TestCase):
    def test_exact_cardinal_knots(self):
        self.assertEqual([120*truncated(j) for j in range(-3,4)], [0,1,26,66,26,1,0])
        half = Fraction(1,2)
        self.assertEqual(sum(truncated(half-j) for j in range(-3,4)), 1)
        self.assertEqual(sum(truncated(half-j, True)-truncated(-half-j, True)
                             for j in range(-3,4)), 1)

    def test_regular_volume(self):
        mesh, groups = polygons(8, "regular")
        values, bound = phasor(mesh, groups)
        analytic = np.exp(1j*math.tau*(mesh["cell"] @ K)) * np.prod(np.sinc(np.array(K)/8))
        self.assertLess(float(abs(values - analytic).max()), bound)
        self.assertLess(bound, 1.e-5)
        self.assertLess(abs(cube_prediction(mesh, 8).mean(axis=0)).max(), 1.e-14)

    def test_periodic_translation(self):
        mesh, groups = polygons(8, "seed1")
        expected, _ = phasor(mesh, groups)
        shift = np.array([-.125, 1.25, 1.])
        for key in ("generators", "face", "cell"):
            mesh[key] = mesh[key] + shift
        new, bound = phasor(mesh, groups)
        self.assertLess(abs(new-expected*np.exp(1j*math.tau*float(shift @ K))).max(), bound)

    def test_coverage_and_exchange(self):
        mesh, groups = polygons(8, "seed1")
        with self.assertRaises(ValueError):
            extensions(mesh, groups[:-1])
        with self.assertRaises(ValueError):
            extensions(mesh, groups + [groups[0]])
        expected = np.zeros_like(mesh["cell"])
        trace = np.ones_like(mesh["normal"])
        stokes(mesh, trace, expected, np.zeros(3), 1.)
        trace[0] = 0.
        with self.assertRaises(ValueError):
            stokes(mesh, trace, expected, np.zeros(3), 1.)

    def test_three_independent_stops(self):
        def row(n):
            values = dict(physical_l1=1./n, rms={k: 1./n for k in DIVERGENCES})
            return dict(n=n, family="test", cubic=values, quintic=values, loss=False)
        small, large = row(8), row(16)
        self.assertTrue(assess([small,large])["release_32"])
        large["loss"] = True
        self.assertFalse(assess([small,large])["release_32"])
        for k in DIVERGENCES:
            large = row(16)
            large["quintic"]["rms"][k] = small["quintic"]["rms"][k]
            self.assertFalse(assess([small,large])["release_32"])
            with self.assertRaises(ValueError):
                assess([small,large,row(32)])


if __name__ == "__main__":
    unittest.main()
