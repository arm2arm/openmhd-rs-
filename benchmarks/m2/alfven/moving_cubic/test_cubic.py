"""Cubic integration, periodic images, support, signs and packet corruption."""
from fractions import Fraction as F
import math
import struct
import unittest

import numpy as np

from cubic import assemble, basis, central_fan, fit, moments, quadrature, recover
from probe import PROFILE, Replies, signed
from test_donor import grid


class Cubic(unittest.TestCase):
    def test_sub_ulp_polygon(self):
        h, d = F(1, 16), F(1, 2**70)
        poly = [(h+x*d, h+y*d, h) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        normal = np.array([0., 0., 1.])
        self.assertEqual(len(set(map(tuple, np.array(poly, dtype=float)))), 1)
        center, arms, areas = central_fan(poly, normal)
        self.assertEqual(center, (h+d/2, h+d/2, h))
        self.assertEqual(areas, [float(d*d/4)]*4)
        self.assertEqual(arms[0], (-d/2, -d/2, 0))
        with self.assertRaisesRegex(ValueError, "oriented"):
            central_fan(poly[::-1], normal)

    def test_unit_triangle(self):
        vertices = np.eye(3)
        vertices[2] = 0.
        center = vertices.mean(axis=0)
        d = vertices-center
        e = np.roll(d, -1, axis=0)
        cov, third = moments(np.zeros(3, dtype=int), d, e, np.full(3, 1./3.))
        want = np.array([[2, -1, 0], [-1, 2, 0], [0, 0, 0]])/36.
        np.testing.assert_allclose(cov[0], want, atol=1e-16, rtol=0.)
        want = np.array([2, -1, 0, -1, 0, 0, 2, 0, 0, 0])/270.
        np.testing.assert_allclose(third[0], want, atol=1e-16, rtol=0.)
        direct = quadrature(center, d, e, 1.).mean(axis=0)
        self.assertAlmostEqual(direct[10], 2.*math.factorial(3)/math.factorial(5))
        self.assertAlmostEqual(direct[11], 2.*math.factorial(2)/math.factorial(5))

    def test_cartesian_image_and_reproduction(self):
        args = grid(8)
        x = args[0]
        keep, inverse, _ = fit(x, 0, .125)
        dx = x[keep]-x[0]
        self.assertTrue(np.any(abs(dx) > .5))
        phi = basis(8.*(dx-np.rint(dx)))
        np.testing.assert_allclose(inverse @ phi, np.eye(20), atol=1e-12, rtol=0.)
        mesh, _, third, fan, _ = assemble(*args, turns=np.zeros_like(x, dtype=int))
        np.testing.assert_allclose(third, 0., atol=1e-16)
        sample = np.zeros_like(x)
        sample[:, 2] = np.sin(2.*np.pi*x[:, 0])
        (field, constant), checks = recover(mesh, fan, [sample, np.ones_like(x)])
        np.testing.assert_allclose(constant, 0., atol=1e-12)
        np.testing.assert_allclose(mesh["vol"] @ field, 0., atol=1e-12)
        self.assertLess(field[0, 1], -5.)
        self.assertEqual(checks["samples"], [81, 81])

    def test_ambiguous_support_and_rank(self):
        x = grid(8)[0]
        with self.assertRaisesRegex(ValueError, "unique"):
            fit(x, 0, .2)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            fit(x, 0, .1)
        with self.assertRaisesRegex(ValueError, "missing"):
            fit(np.zeros_like(x), 0, .125)

    def test_signed_observation(self):
        raw = np.eye(3)
        for i in range(3):
            mutated = raw.copy()
            mutated[:, i] *= -1
            with self.assertRaisesRegex(ValueError, "mismatch"):
                signed(mutated, raw)

    def test_native_packet_identity(self):
        labels = (b"periodic-shared-face-cubic-curl-v1", PROFILE.encode(), b"a-point-b-cell-average-v1")
        header = b"".join(struct.pack("<Q", len(s))+s for s in labels)
        raw = header+struct.pack("<Q", 512)+np.zeros((512, 6), dtype="<f8").tobytes()
        with self.assertRaisesRegex(ValueError, "identity"):
            Replies(raw).decode("metric")
        with self.assertRaisesRegex(ValueError, "truncated"):
            Replies(raw[:-1]).decode(PROFILE)
        extra = Replies(raw+b"\0")
        extra.decode(PROFILE)
        with self.assertRaisesRegex(ValueError, "trailing"):
            extra.finish()


if __name__ == "__main__":
    unittest.main()
