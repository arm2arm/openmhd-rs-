"""Known moving EMFs, a single rotational wave, and conservative incidence controls."""
import unittest

import numpy as np

from face_fan import solve, times
from physical_flux import audit, mesh, traces
from scalar import GAMMA
from test_donor import grid


def vector(v):
    return np.asarray([v], dtype=float)


def primitive(v, b):
    return np.column_stack((np.ones(len(v)), v, np.ones(len(v)), b))


def state(volume, velocity, field):
    result = np.zeros((len(volume), 12))
    result[:, 0] = volume
    result[:, 1:4] = times(volume, velocity)
    result[:, 4] = volume*(1./(GAMMA-1.)+.5*(velocity**2+field**2).sum(axis=1))
    result[:, 9:12] = field
    return result


class FaceTests(unittest.TestCase):
    def test_constant_moving_oblique_solution(self):
        normal = vector([2., -1., 2.])/3.
        boost = vector([10., 7., -3.])
        v, b = boost+vector([.4, .1, -.2]), vector([.4, -.1, .6])
        q = primitive(v, b)
        result = solve(q, q, normal, boost, np.array([.56]))
        expected = np.sum((v-boost)*normal)*b-np.sum(b*normal)*v
        np.testing.assert_allclose(result.induction, expected, atol=1.e-13, rtol=0.)
        np.testing.assert_allclose(result.tangential_emf+result.normal_emf, np.cross(v, b),
                                   atol=1.e-13, rtol=0.)
        np.testing.assert_allclose(result.magnetic, b, atol=1.e-14, rtol=0.)

    def test_right_going_rotational_wave_and_pressure_mix(self):
        n = vector([1., 0., 0.])
        w = np.zeros_like(n)
        l = primitive(vector([0., -.3, 0.]), vector([.7, .3, 0.]))
        r = primitive(vector([0., 0., -.3]), vector([.7, 0., .3]))
        wave = solve(l, r, n, w, np.ones(1))
        expected = vector([0., .21, 0.])
        np.testing.assert_allclose(wave.induction, expected, atol=1.e-14, rtol=0.)
        mixed = solve(l, r, n, w, np.array([.25]))
        emf = .25*np.cross(n, expected)+.75*mixed.hll_emf
        np.testing.assert_allclose(mixed.tangential_emf, emf, atol=1.e-14, rtol=0.)
        self.assertGreater(float(np.max(abs(emf-wave.tangential_emf))), .01)

    def test_face_reversal_and_zero_normal_field(self):
        n, w = vector([0., 1., 0.]), vector([.3, -.1, .2])
        l = primitive(vector([.1, -.2, .5]), vector([.4, .2, -.1]))
        r = primitive(vector([-.2, .3, -.1]), vector([.3, -.2, .1]))
        a = solve(l, r, n, w, np.array([.68]))
        b = solve(r, l, -n, w, np.array([.68]))
        np.testing.assert_allclose(a.induction, -b.induction, atol=2.e-14, rtol=0.)
        np.testing.assert_allclose(a.normal_emf+a.tangential_emf, b.normal_emf+b.tangential_emf,
                                   atol=2.e-14, rtol=0.)

    def test_reject_inadmissible_or_unsupported_signals(self):
        n, w = vector([0., 0., 1.]), vector([0., 0., 0.])
        q = primitive(w, w)
        with self.assertRaisesRegex(ValueError, "straddling"):
            solve(q, q, n, n*4., np.ones(1))
        q[0, 4] = -.1
        with self.assertRaisesRegex(ValueError, "primitive"):
            solve(q, q, n, w, np.ones(1))

    def test_periodic_moving_volume_and_corruption(self):
        args = grid()
        p, _, volume, velocity, boost = args[:5]
        velocity[:, 2] = .125*np.sin(2.*np.pi*p[:, 2])
        data = mesh(*args)
        u = np.zeros_like(p)+boost
        b = np.zeros_like(p)+[.1, -.2, .4]
        v = u+[.1, .2, .3]
        gas = state(volume, v, b)
        expected = np.cross(v-u, b)
        q = primitive(v, b)
        left, right, weights = traces(data, volume, gas)
        np.testing.assert_allclose(left, q[data.left], atol=1.e-13, rtol=0.)
        np.testing.assert_allclose(right, q[data.right], atol=1.e-13, rtol=0.)
        self.assertTrue(np.all(weights == 1.))
        control = audit(data, volume, gas, u, boost, expected, np.zeros_like(u))
        self.assertGreater(control["fixed_volume"], .01)
        self.assertGreater(control["omit_auxiliary"], .01)
        with self.assertRaisesRegex(ValueError, "induction"):
            audit(data, volume, gas, u, boost, expected, np.ones_like(u))
        with self.assertRaisesRegex(ValueError, "electromotive"):
            audit(data, volume, gas, u, boost, expected+1., np.zeros_like(u))


if __name__ == "__main__":
    unittest.main()
