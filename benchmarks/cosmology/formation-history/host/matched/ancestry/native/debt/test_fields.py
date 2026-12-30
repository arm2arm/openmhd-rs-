import unittest

import numpy as np

from fields import GM, Inventory, heat, phase, tail, vicinity


class Checks(unittest.TestCase):
    def test_entropy(self):
        gas = np.zeros((3, 16))
        gas[:, 3], gas[:, 4], gas[:, 15] = [1., 2., 4.], [2., 2., 4.], [1., 1., 2.]
        gas[:, 7], gas[:, 10] = [5., 5., 7.], [-4., 1., -2.]
        gas[:, 11] = GM*np.array([3., 4., 5.])*(gas[:, 15]/gas[:, 3])**GM
        u, kinetic, residual = heat(gas)
        np.testing.assert_array_equal(u, [3., 4., 5.])
        self.assertEqual(sum(kinetic), 5.)
        detail = Inventory(gas[:, 3], gas[:, 15], u, gas[:, 10])
        self.assertEqual(detail.total["negative"], 6.)
        self.assertEqual(detail.total["positive"], 1.)
        self.assertEqual(detail.net, -5.)
        self.assertAlmostEqual(detail.partition(u+gas[:, 10] <= 0, 2)[1]["mass"], 1/7)
        gas[1, 11] *= 2.
        with self.assertRaisesRegex(ValueError, "entropy and energy"):
            heat(gas)

    def test_bins(self):
        bins = phase(np.array([.5, 1., 10., 100.]), np.array([1., 100., 1e4, 7.]))
        np.testing.assert_array_equal(bins, [0, 4, 8, 9])
        self.assertAlmostEqual(tail(np.array([2., 98.]), np.array([4., 6.])), .2)
        self.assertIsNone(tail(np.ones(3), np.zeros(3)))
        w = Inventory(np.ones(3), np.ones(3), np.ones(3), np.zeros(3))
        self.assertIsNone(w.partition(np.zeros(3, dtype=int), 4)[1]["negative"])
        with self.assertRaisesRegex(ValueError, "incomplete partition"):
            w.partition(np.array([0, 1, 3]), 3)

    def test_union(self):
        sites = np.array([[49.75, 0., 0.], [49.75, 0., 0.]])
        x = np.array([[.25, 0., 0.], [49.8, 0., 0.], [.251, 0., 0.], [49.75, -50., .5]])
        np.testing.assert_array_equal(vicinity(x, sites, .5), [True, True, False, True])
        with self.assertRaises(ValueError):
            vicinity(x, sites[:0], .5)
