"""Analytic, algebraic and corruption tests of the independent screening check."""
import io
import unittest

import numpy as np

from advective import GUIDE
from donor import surface
from read_screen import read_source
from screen import Curl, assemble, covariance, rows, verify
from test_donor import grid


def direct_problem():
    """Build a dense reference by multiplying independent skew blocks."""
    n = 5
    rng = np.random.default_rng(413)
    op = Curl(rng.normal(size=(3, n, n)), rng.uniform(.1, .7, n))
    matrix = np.zeros((3*n, 3*n))
    for i in range(n):
        for j in range(n):
            x, y, z = op.g[:, i, j]
            matrix[3*i:3*i+3, 3*j:3*j+3] = [[0, -z, y], [z, 0, -x], [-y, x, 0]]
    star = matrix.T * np.repeat(op.volume, 3)
    normal = star @ matrix
    diagonal = np.diag(normal)
    state, rates, source = np.zeros((n, 12)), np.zeros((n, 30)), np.zeros((n, 9))
    potential, raw, geom, defect = rng.normal(size=(4, 3*n))
    state[:, 5:8] = potential.reshape(n, 3)
    state[:, 9:12] = (matrix @ potential).reshape(n, 3)+GUIDE
    rates[:, 24:27] = raw.reshape(n, 3)
    z = np.linalg.solve(normal+np.diag(diagonal), .125*(star @ defect))
    rates[:, 27:] = z.reshape(n, 3)
    source[:, :3] = (geom + matrix @ raw + defect).reshape(n, 3)
    source[:, 3:6] = geom.reshape(n, 3)
    source[:, 6:] = defect.reshape(n, 3)
    return op, state, rates, source


class ScreenTests(unittest.TestCase):
    def test_quadratic_face_integral(self):
        args = grid(8)
        position = args[0]
        fan = surface(position, *args[5:], None)
        cov = covariance(fan)
        expected = np.array([0., 0., 0., 1., 0., 1.])/(12*64.)
        np.testing.assert_allclose(cov[0], expected, atol=1.e-17, rtol=0.)
        ids, w = rows(position, .125, 0, fan.centroid[:1], cov[:1])
        delta = position[ids]-position[0]
        delta -= np.rint(delta)
        x, y, z = delta.T
        f = 2.+x+3.*x*x+4.*y*y-5.*z*z+x*y
        exact = 2.+1./16.+3./256.-1./(12*64.)
        self.assertAlmostEqual(float((w @ f)[0]), exact, places=12)

    def test_periodic_curl_and_volume_adjoint(self):
        op = assemble(*grid(8))
        rng = np.random.default_rng(2609)
        a, b = rng.normal(size=(2, 512, 3))
        self.assertLess(float(np.max(abs(op.apply(np.ones_like(a))))), 1.e-12)
        self.assertLess(float(np.max(abs(op.volume @ op.apply(a)))), 1.e-12)
        self.assertAlmostEqual(float(np.sum(op.apply(a)*b*op.volume[:, None])),
                               float(np.sum(a*op.dual(b))), places=12)

    def test_dense_block_solve_and_source_controls(self):
        args = direct_problem()
        for dt, stage in ((.125, "OLD"), (.25, "STAR")):
            result = verify(*args, dt, stage)
            self.assertLess(result["normal"], 1.e-13)
            for name in ("unscreened", "swapped", "static"):
                self.assertGreater(result[name], .01)

    def test_inconsistent_samples_and_scales(self):
        for i, j in ((1, 9), (2, 25), (2, 29), (3, 0), (3, 4), (3, 8)):
            args = direct_problem()
            args[i][2, j] += .01
            with self.subTest(array=i, column=j), self.assertRaises(ValueError):
                verify(*args, .125, "OLD")
        with self.assertRaisesRegex(ValueError, "normal residual"):
            verify(*direct_problem(), .125, "STAR")

    def test_exact_zero_rhs_requires_zero_correction(self):
        op, state, rates, source = direct_problem()
        rates.fill(0.)
        source.fill(0.)
        self.assertEqual(verify(op, state, rates, source, .125, "OLD")["rhs"], 0.)
        rates[0, -1] = 1.e-100
        with self.assertRaisesRegex(ValueError, "RHS floor"):
            verify(op, state, rates, source, .125, "OLD")

    def test_explicit_clock_and_owner(self):
        raw = b"SCREEN 1 STAR 0 2 1 3fc0000000000000\nS x"+b" 0000000000000000"*9+b"\n"
        args = [b"x"], 1, "STAR", (0, 2), .125
        self.assertEqual(read_source(io.BytesIO(raw), *args).shape, (1, 9))
        for word, change in ((b"x", b"y"), (b"STAR", b"OLD"), (b"3fc0", b"3fd0"),
                             (b" 2 ", b" 3 "), (b"0000000000000000", b"7ff0000000000000")):
            with self.assertRaises(ValueError):
                read_source(io.BytesIO(raw.replace(word, change)), *args)


if __name__ == "__main__":
    unittest.main()
