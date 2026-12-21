"""Check orientation, affine Stokes flux and independent flux moments."""

import unittest
from unittest.mock import patch

import numpy as np

import identity
from m2b_periodic_geometry import irregular_with_ridges
from m2c_shared_face_spatial import ordered_polygons, polygon_moments, positions
from run_case import magnetic


class Flux(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m, vertices, groups = irregular_with_ridges(5, positions(5, "seed1"))
        cls.mesh = m
        cls.triangles = list(polygon_moments(m, ordered_polygons(m, vertices, groups)))
        cls.fan = identity.chart(m, cls.triangles)

    def test_linear_integral_and_gauge(self):
        # A_z=y has curl (1,0,0). The face is in the yz plane.
        p = np.array([[0., 1., 0.], [0., 0., 1.], [0., -1., -1.]])
        for shift in (0., .25):
            cuts, outside = identity.triangles(np.zeros(3, dtype=int), np.zeros((1, 3)), p,
                                               np.array([1, 2, 0]), np.full(3, .5),
                                               p[:, 1]+shift, np.array([shift]))
            np.testing.assert_array_equal(cuts, [.5, .5, .5])
            self.assertEqual(outside.sum(), 1.5)

    def test_reversed_incidence(self):
        original = identity.incidence

        def reverse(left, right, *args):
            a, b = left.copy(), right.copy()
            a[0], b[0] = right[0], left[0]
            return original(a, b, *args)

        with patch.object(identity, "incidence", reverse), self.assertRaisesRegex(ValueError, "imbalance"):
            identity.chart(self.mesh, self.triangles)

    def test_same_means_different_flux(self):
        m = self.mesh
        samples = np.zeros_like(m["cell"])
        samples[:, 2] = np.sin(np.arange(len(samples))*.731)
        avg = (samples[m["left"]]+samples[m["right"]])*.5
        b, _ = magnetic(m, avg)
        result = identity.measure(m, self.fan, avg[:, 2], samples, b)
        self.assertGreater(result["maximum_flux_change"], 1.e-5)
        self.assertLess(result["zero"]["flux_balance_rms"], 1.e-12)

    def test_mismatched_average(self):
        m = self.mesh
        a = np.zeros_like(m["cell"])
        a[0, 2] = .125
        avg = np.zeros_like(m["normal"])
        b, _ = magnetic(m, avg)
        avg[0, 2] += 1.
        with self.assertRaisesRegex(ValueError, "identity"):
            identity.measure(m, self.fan, avg[:, 2], a, b)


if __name__ == "__main__":
    unittest.main()
