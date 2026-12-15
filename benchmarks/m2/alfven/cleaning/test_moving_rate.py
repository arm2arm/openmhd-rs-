"""Controlled complete moving Cartesian families and a direct difference check."""
import unittest

import numpy as np

from advective import GUIDE
from moving_rate import audit, evaluate
from screen import assemble
from surface_rate import motion
from test_donor import grid


def deformation(t):
    args = grid(8)
    p, offset, volume, velocity = args[:4]
    speed = .05*np.cos(2.*np.pi*p[:, 0])
    velocity[:, 0] = speed
    p[:, 0] += t*speed
    before = .125+t*(speed-np.roll(speed, 64))
    after = .125+t*(np.roll(speed, -64)-speed)
    volume[:] = (before+after)/128.
    offset[:, 0] = (after-before)/4.
    vertices = args[-1].reshape(len(p), -1, 3)
    vertices[:, :, 0] = .5*np.where(vertices[:, :, 0] < 0., -before[:, None], after[:, None])
    return args


class MotionTests(unittest.TestCase):
    def test_instantaneous_volume_centroid_and_face_rates(self):
        args = deformation(0.)
        result = motion(*args)
        u = args[3][:, 0]
        before, after = np.roll(u, 64), np.roll(u, -64)
        np.testing.assert_allclose(result.velocity[:, 0], .25*(before+2*u+after), atol=1.e-14)
        np.testing.assert_allclose(result.dilation, 4.*(after-before), atol=1.e-14)
        np.testing.assert_allclose(result.basis_rate[:3*len(u):3, 0], 0., atol=1.e-14)
        np.testing.assert_allclose(result.basis_rate[1:3*len(u):3, 0], (after-before)/16., atol=1.e-14)
        self.assertEqual(result.report["edges"], 512*12)

    def test_fixed_values_and_secant_convergence(self):
        # Off the uniform mesh, two directions have nonzero area rates.
        t = .027
        args = deformation(t)
        movement = motion(*args)
        data = np.random.default_rng(42).normal(size=(512, 3))
        field, jets, face, volume, closure = evaluate(args[0]+args[1], data, movement)
        derivative = jets+face+volume
        self.assertGreater(float(np.max(abs(derivative))), .01)
        self.assertLess(float(np.max(abs(closure))), 2.e-12)
        np.testing.assert_allclose(field, assemble(*args).apply(data), atol=2.e-12, rtol=0.)
        errors = []
        for dt in (2.**-9, 2.**-10):
            a, b = [assemble(*deformation(t+sign*dt)).apply(data) for sign in (-1, 1)]
            errors.append(float(np.max(abs((b-a)/(2.*dt)-derivative))))
        self.assertLess(errors[1], .32*errors[0])
        self.assertLess(errors[1], 2.e-5)

    def test_static_rate_and_corrupted_input(self):
        args = grid(8)
        m = motion(*args)
        state, source = np.zeros((512, 12)), np.zeros((512, 9))
        state[:, 5:8] = [.5, 1., -2.]
        state[:, 9:12] = GUIDE
        report = audit(args[0], m, state, source)
        self.assertEqual(report["rate"], 0.)
        source[4, 3] = 1.e-6
        with self.assertRaisesRegex(ValueError, "moving derivative"):
            audit(args[0], m, state, source)

    def test_refuse_shifted_edge(self):
        args = grid(8)
        args[-1][0, 1:] += .003
        with self.assertRaisesRegex(ValueError, "edge"):
            motion(*args)


if __name__ == "__main__":
    unittest.main()
