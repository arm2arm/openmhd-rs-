"""Run with NumPy and one BLAS thread."""
import io
import itertools
import unittest

import numpy as np

from ordered import fit_ordered, solve_grams
from review import prediction
from scalar import PHI, check_step, fit_divergence, images, source


class ScalarTests(unittest.TestCase):
    def test_images_include_near_half_period_twins(self):
        points = np.array([[0, 0, 0], [.5, 0, 0], [.98, -.02, .99],
                           [.44, .44, .44], [.1, .49, .03]])
        for i in range(len(points)):
            for radius in (.49, .5, .52, .69):
                ids, offset, weights = images(points, i, radius)
                actual = sorted((j, *d.round(12), round(w, 12))
                                for j, d, w in zip(ids, offset, weights))
                expected = []
                for j, point in enumerate(points):
                    for lift in itertools.product(range(-2, 3), repeat=3):
                        d = point - points[i] + lift
                        q = d @ d / radius**2
                        if q < 1:
                            expected.append((j, *d.round(12), round((1 - q)**2, 12)))
                self.assertEqual(actual, sorted(expected))
                ordered = images(points, i, radius, ordered=True)
                np.testing.assert_array_equal(ordered[0], ids)
                np.testing.assert_allclose(ordered[2], weights, rtol=0, atol=1e-14)
        with self.assertRaises(ValueError):
            images(points, 0, .71)

    def test_polynomial_and_independent_columns(self):
        # A compact, full-rank patch without seam crossings.
        points = np.array(list(itertools.product([.18, .24, .33], repeat=3)))
        volume = np.full(len(points), .1**3)
        x, y, z = points.T
        state = np.zeros((len(points), 12))
        state[:, 5:8] = np.column_stack((x*x + y, x*y, 3*z + x*z))
        a, b = fit_divergence(points, volume, state, -2 * state)
        np.testing.assert_allclose(a, 4*x + 3, rtol=0, atol=1e-12)
        np.testing.assert_allclose(b, -2*a, rtol=0, atol=1e-12)
        fixed = fit_ordered(points, volume, state, -2 * state)
        np.testing.assert_allclose(fixed, [a, b], rtol=0, atol=2e-12)
        for fit in (fit_divergence, fit_ordered):
            with self.assertRaises(ValueError):
                fit(np.zeros_like(points), volume, state)

    def test_ordered_solve_and_condition_stop(self):
        random = np.random.default_rng(42)
        design = random.standard_normal((7, 40, 10))
        matrix = design.transpose(0, 2, 1) @ design
        rhs = random.standard_normal((7, 10, 6))
        expected = np.linalg.solve(matrix, rhs)
        np.testing.assert_allclose(solve_grams(matrix.copy(), rhs.copy()), expected,
                                   rtol=0, atol=1e-14)
        matrix[0] = np.diag([1e-6] + [1.] * 9)
        with self.assertRaises(ValueError):
            solve_grams(matrix, rhs)

    def test_heun_and_bad_controls(self):
        old = np.zeros((2, 12))
        old[:, 0] = 1
        old[:, 4] = 1.5
        old[:, PHI] = [.5, -.8]
        dt = .005
        opening = source(np.ones(2), old, np.array([-.3, .7]))
        star = old.copy()
        star[:, PHI] += dt * opening[0]
        predicted = source(np.array([1.2, .8]), star, np.array([.6, -.2]))
        end = old.copy()
        end[:, PHI] += .5 * dt * (opening[0] + predicted[0])
        metrics = check_step(dt, old, star, end, opening, predicted)
        for key in ("freeze_radius", "freeze_source", "omit_damping", "omit_divergence"):
            self.assertGreater(metrics[key], 1e-6)
        for obj in (star, end):
            with self.assertRaises(ValueError):
                obj[1, PHI] += 1e-9
                check_step(dt, old, star, end, opening, predicted)
            obj[1, PHI] -= 1e-9
        old[0, 4] = 0
        with self.assertRaises(ValueError):
            source(np.ones(2), old, np.zeros(2))

    def test_bad_predictor_records(self):
        header = b"PREDICTOR 1 0 4096 512\n"
        line = b"P a" + b" 0000000000000000" * 12 + b"\n"
        ids = [b"a"] * 512
        for data in (header + line * 511, header.replace(b"4096", b"4") + line * 512,
                     header + line.replace(b"a", b"b") * 512,
                     header + line.replace(b"0000000000000000", b"7ff0000000000000") * 512):
            with self.assertRaises(ValueError):
                prediction(io.BytesIO(data), ids, 1, 0, 4096)


if __name__ == "__main__":
    unittest.main()
