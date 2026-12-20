"""Small independent checks before the 8³ geometry."""

from math import factorial
from types import SimpleNamespace
import unittest

import numpy as np

from audit import main
from moments import TERMS, correct, design, lifted_row, polygon_targets, reverse_check


class MomentTests(unittest.TestCase):
    def test_exact_unit_triangle(self):
        fourth, all_terms = polygon_targets(np.array([[[1., 0., 0.]]]), np.array([[[0., 1., 0.]]]),
                                           np.array([[0.5]]))
        expected = [0. if 2 in t else 2*factorial(t.count(0))*factorial(t.count(1))/factorial(len(t)+2)
                    for t in TERMS]
        self.assertEqual(len(expected), 35)
        np.testing.assert_allclose(all_terms[0], expected, atol=1e-14, rtol=0)
        np.testing.assert_allclose(fourth[0], expected[20:], atol=1e-14, rtol=0)

    def test_reproduction_and_minimum_correction(self):
        x = design(np.random.default_rng(42).normal(size=(71, 3)))
        target = np.eye(35)[0]
        a = np.linalg.lstsq(x[:, :20].T, target[:20], rcond=None)[0]
        w, _, _ = correct(x, a, target[20:])
        reverse, _ = reverse_check(x, a, target[20:])
        np.testing.assert_allclose(w @ x, target, atol=1e-12, rtol=0)
        np.testing.assert_allclose(w, reverse, atol=1e-12, rtol=0)
        null = np.linalg.qr(x, mode="complete")[0][:, 35:]
        np.testing.assert_allclose((w-a) @ null, 0, atol=1e-12)
        self.assertGreater(max(abs(a @ x[:, 20:])), 1e-3)

    def test_distinct_images_and_restored_intercepts(self):
        # The same two real owners occur in both image charts.
        supports = [(np.array([[0, 0, 0, 0], [1, 0, 0, 0]]), np.zeros((2, 20)))] * 2
        keys, _, a = lifted_row(supports, np.zeros((2, 3)), np.zeros(3), 0, 1, np.array([1, 0, 0]),
                                np.zeros((3, 3)), np.zeros(10), 1.)
        self.assertEqual(len(keys), 4)
        np.testing.assert_array_equal(a, [0.5, 0.5, 0., 0.])

    def test_dependent_columns_rejected(self):
        x = design(np.random.default_rng(43).normal(size=(71, 3)))
        x[:, -1] = x[:, -2]
        for solve in (correct, reverse_check):
            with self.assertRaises(ValueError):
                solve(x, np.ones(71), np.zeros(15))

    def test_fine_requires_coarse(self):
        with self.assertRaisesRegex(ValueError, "8³ result required"):
            main(SimpleNamespace(n=16, coarse=None))


if __name__ == "__main__":
    unittest.main()
