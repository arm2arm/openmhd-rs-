"""Analytic controls for the same-snapshot periodic force reference."""

from itertools import product
import unittest

import numpy as np

from ewald_force import ewald, tail_bound


class EwaldForceTests(unittest.TestCase):
    def test_close_pair_attracts_and_the_two_splits_agree(self):
        positions = np.array([[63 / 64, 1 / 8, 5 / 8], [0., 1 / 8, 5 / 8]])
        weights = np.array([1 / 3, 2 / 3])
        indices = np.arange(2)
        a, distance = ewald(positions, weights, indices, 4, 9)
        b, _ = ewald(positions, weights, indices, 6, 13)
        self.assertEqual(distance, 1 / 64)
        self.assertGreater(a[0, 0], 0.)
        self.assertLess(a[1, 0], 0.)
        self.assertLess(abs(a[0, 0] / (weights[1] * 64**2) - 1), 1e-4)
        np.testing.assert_allclose(a, b, atol=1e-10, rtol=2e-13)
        np.testing.assert_allclose(weights @ a, 0., atol=1e-11, rtol=0.)
        self.assertLess(tail_bound(4, 9), 1e-10)
        self.assertLess(tail_bound(6, 13), 1e-10)

    def test_regular_periodic_lattice_and_joint_subcell_translation(self):
        positions = np.array(list(product((1 / 4, 3 / 4), repeat=3)))
        weights = np.full(len(positions), 1 / len(positions))
        indices = np.arange(len(positions))
        balanced, _ = ewald(positions, weights, indices, 4, 9)
        np.testing.assert_allclose(balanced, 0., atol=4e-13, rtol=0.)
        positions[0] += [1 / 64, -1 / 32, 0.]
        original, _ = ewald(positions, weights, indices, 4, 9)
        translated, _ = ewald((positions + [1 / 8, 5 / 16, 3 / 64]) % 1., weights, indices, 4, 9)
        self.assertGreater(float(np.max(np.abs(original))), 0.01)
        np.testing.assert_allclose(original, translated, atol=4e-13, rtol=2e-13)
