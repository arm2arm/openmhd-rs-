import unittest

import numpy as np

from attribution import change, evaluate, split, verify_signed
from reference import polygons


class SignedTests(unittest.TestCase):
    def test_constants_and_mode(self):
        mesh, _ = polygons(8, "regular")
        phase = 2*np.pi*mesh["cell"][:, 0]
        field = np.zeros_like(mesh["cell"])
        field[:, 0] = np.sin(phase)
        const = np.full_like(field, 3.)
        a, b = evaluate(mesh, [const, field])
        np.testing.assert_allclose(a, 0., atol=1e-13)
        expected = 8*np.sin(2*np.pi/8)*np.cos(phase)
        for j in (0, 1):
            np.testing.assert_allclose(b[:, j], expected, atol=1e-12)
        self.assertGreater(abs(b[:, 2]-b[:, 3]).max(), .01)

    def test_periodic_images_and_reversal(self):
        g, _ = polygons(8, "seed1")
        field = np.cos(2*np.pi*g["cell"])
        d = evaluate(g, [field])
        l, r, image = g["left"], g["right"], g["image"]
        flipped = dict(g, left=r, right=l, normal=-g["normal"],
                       image=-image, face=g["face"]-image)
        verify_signed(d, evaluate(flipped, [field]), 1.)
        move = np.arange(3*len(field)).reshape(field.shape) % 5 - 2
        shifted = dict(g, cell=g["cell"]+move, face=g["face"]+move[l],
                       image=image+move[l]-move[r])
        verify_signed(d, evaluate(shifted, [field]), 1.)

    def test_signed_failure_and_cross_term(self):
        a = np.array([1., -2., 3.])
        v = np.array([.5, .25, .25])
        with self.assertRaises(ValueError):
            verify_signed(a, -a, 1.)
        b = a.copy()
        b[0] += 1.e-9
        with self.assertRaises(ValueError):
            verify_signed(a, b, 1.)
        start = split(v, a, a, 1.)
        end = split(v, a, -a, 1.)
        delta = change(start, end)
        self.assertEqual(delta["total"], 0.)
        self.assertEqual(delta["cross"], -15.)
        self.assertEqual(delta["residual"], 15.)


if __name__ == "__main__":
    unittest.main()
