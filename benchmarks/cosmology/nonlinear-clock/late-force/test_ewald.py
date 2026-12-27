"""Small analytic and archived-algorithm controls. No production input needed."""

from itertools import product
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from ewald import SPLITS, enclosed_spline, ewald, read_catalogue, reciprocal_force, tail_bound


def archived_modes(x, weight, targets, alpha, modes):
    """Original direct k-vector algorithm at 3dc41ea718, without axis factoring."""
    vectors = math.tau * np.array(
        [n for n in product(range(-modes, modes + 1), repeat=3) if n > (0, 0, 0)]
    )
    force = np.zeros((len(targets), 3), dtype=np.float64)
    for start in range(0, len(vectors), 32):
        k = vectors[start:start + 32]
        k2 = np.einsum("ij,ij->i", k, k)
        mass = weight @ np.exp(-1j * (x @ k.T))
        target_phase = np.exp(1j * (x[targets] @ k.T))
        response = (target_phase * mass).imag
        kernel = (-8 * math.pi) * np.exp(-k2 / (4 * alpha ** 2)) / k2
        force += response @ (kernel[:, None] * k)
    return force


def shell_integral(u):
    # Independent quadrature of the two polynomial radial densities.
    nodes, weights = np.polynomial.legendre.leggauss(4)
    total = 0.
    for a, b in ((0., min(u, 0.5)), (0.5, min(u, 1.))):
        if b > a:
            r = (b + a + (b - a) * nodes) / 2
            kernel = 32 * (1 - 6 * r ** 2 + 6 * r ** 3) if a == 0 else 64 * (1 - r) ** 3
            total += (b - a) / 2 * np.sum(weights * r ** 2 * kernel)
    return total


class TestEwald(unittest.TestCase):
    def test_axis_factors_match_direct_archived_modes_across_blocks(self):
        x = np.array([[0.03, 0.44, 0.1], [0.08, 0.6, 0.1], [0.99, 0.3, 0.2],
                      [0.47, 0.97, 0.6], [0.81, 0.2, 0.5]])
        target = np.array([0, 2, 4])
        weights = np.array([1., 3., 2., 4., 7.]) / 17
        for alpha, modes in SPLITS.items():
            direct = archived_modes(x, weights, target, alpha, modes)
            for block in (2, 4096):
                factored = reciprocal_force(x, weights, target, alpha, modes, block)
                np.testing.assert_allclose(factored, direct, atol=4e-13, rtol=2e-13)
            self.assertLess(tail_bound(alpha, modes), 1e-10)

    def test_periodic_pair_attracts_and_splits_agree(self):
        x = np.array([[63 / 64, 1 / 8, 5 / 8], [0., 1 / 8, 5 / 8]])
        w = np.array([1 / 3, 2 / 3])
        a, distance, pairs = ewald(x, w, np.arange(2), 4, 9)
        b, _, _ = ewald(x, w, np.arange(2), 6, 13)
        np.testing.assert_array_equal(distance, [1 / 64] * 2)
        np.testing.assert_array_equal(pairs, [0, 0])
        self.assertGreater(a[0, 0], 0.)
        self.assertLess(a[1, 0], 0.)
        self.assertLess(abs(a[0, 0] / (w[1] * 64 ** 2) - 1), 1e-4)
        np.testing.assert_allclose(a, b, atol=1e-10, rtol=2e-13)
        np.testing.assert_allclose(w @ a, 0., atol=1e-11, rtol=0.)

    def test_lattice_balance_and_subcell_translation(self):
        x = np.array(list(product((1 / 4, 3 / 4), repeat=3)))
        w = np.full(len(x), 1 / len(x))
        target = np.arange(len(x))
        balanced, _, _ = ewald(x, w, target, 4, 9)
        np.testing.assert_allclose(balanced, 0., atol=4e-13, rtol=0.)
        x[0] += [1 / 64, -1 / 32, 0.]
        a, _, _ = ewald(x, w, target, 4, 9)
        b, _, _ = ewald((x + [1 / 8, 5 / 16, 3 / 64]) % 1., w, target, 4, 9)
        self.assertGreater(float(np.max(np.abs(a))), 0.01)
        np.testing.assert_allclose(a, b, atol=4e-13, rtol=2e-13)

    def test_spline_mass_and_periodic_nearest_image_replacement(self):
        radius = 1 / 16
        weight = np.array([0.75, 0.25])
        for u in (0.25, 0.5, 0.75, 1., 1.25):
            r = u * radius
            fraction = shell_integral(u)
            self.assertAlmostEqual(float(enclosed_spline(np.array([u]))[0]), fraction, places=13)
            x = np.array([[1 - r, 0., 0.], [0., 0., 0.]])
            target = np.arange(2)
            point, _, _ = ewald(x, weight, target, 4, 9)
            soft, nearest, count = ewald(x, weight, target, 4, 9, radius)
            other, _, _ = ewald(x, weight, target, 6, 13, radius)
            np.testing.assert_array_equal(nearest, [r] * 2)
            np.testing.assert_array_equal(count, [int(u < 1)] * 2)
            correction = np.zeros_like(soft)
            correction[:, 0] = np.array([weight[1], -weight[0]]) * ((fraction - 1) / r ** 2)
            np.testing.assert_allclose(soft - point, correction, atol=1e-10, rtol=2e-13)
            np.testing.assert_allclose(soft, other, atol=1e-10, rtol=2e-13)
            np.testing.assert_allclose(weight @ soft, 0., atol=1e-11, rtol=0.)

    def test_bad_snapshot_or_unresolved_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "initial.csv"
            data.write_text("id,mass,x,y,z,vx,vy,vz,qx,qy,qz\n")
            with self.assertRaisesRegex(ValueError, "digest"):
                read_catalogue(data)
        x = np.zeros((2, 3))
        w = np.array([0.5, 0.5])
        with self.assertRaisesRegex(ValueError, "coincident"):
            ewald(x, w, np.arange(2), 4, 9, 0.01)
        x[0, 0] = 0.4
        for targets in ([0, 0], [1, 0], [2], [-1], []):
            with self.assertRaises(ValueError):
                ewald(x, w, np.array(targets), 4, 9)
        for masses in ([1., 0.], [0.2, 0.3], [math.nan, 0.5]):
            with self.assertRaises(ValueError):
                ewald(x, np.array(masses), np.arange(2), 4, 9)
        for args in ((4, 13, 0.1), (6, 13, 0.5)):
            with self.assertRaises(ValueError):
                ewald(x, w, np.arange(2), *args)


if __name__ == "__main__":
    unittest.main()
