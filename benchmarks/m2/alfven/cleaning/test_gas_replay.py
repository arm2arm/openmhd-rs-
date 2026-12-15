"""Analytic gas fluxes, geometric conservation, and coupled stage controls."""
from fractions import Fraction
import unittest

import numpy as np

from advective import GUIDE
from direct import Operators, measure
from gas_replay import adjust, compare_gas, coupled, solve, stage, sweep
from physical_flux import mesh
from test_donor import grid
from test_physical_flux import primitive, state, vector


def analytic(q, n, w):
    # Compute the analytic flux on the represented inputs as rationals.
    # In a large uniform boost the two normal speeds almost cancel.
    exact = np.vectorize(lambda x: Fraction.from_float(float(x)), otypes=[object])
    q, n, w = map(exact, (q, n, w))
    rho, v, p, b = q[0, 0], q[0, 1:4], q[0, 4], q[0, 5:]
    pressure = p+(b@b)/2
    u = (3*p+rho*(v@v)+b@b)/2
    vn = v@n[0]
    speed = vn-w[0]@n[0]
    momentum = rho*speed*v+pressure*n[0]-(b@n[0])*b
    return np.array([[rho*speed, *momentum, u*speed+vn*pressure-(v@b)*(b@n[0])]], dtype=float)


class GasTests(unittest.TestCase):
    def test_uniform_two_frames(self):
        normal = vector([2., -1., 2.])/3.
        for w in (vector([0., 0., 0.]), vector([10., 7., -3.])):
            q = primitive(w+vector([.4, .1, -.2]), vector([.4, -.1, .6]))
            for gas in solve(q, q, normal, w, np.array([.56])):
                np.testing.assert_allclose(gas, analytic(q, normal, w), atol=4.e-14, rtol=0.)

    def test_contact_and_hll(self):
        n = vector([1., 0., 0.])
        w = vector([.5, 0., 0.])
        a = primitive(w+.25, vector([.5, .25, 0.]))
        b = a.copy()
        b[0, 0] = 2.
        flux, hll = solve(a, b, n, w, np.ones(1))
        np.testing.assert_allclose(flux, analytic(a, n, w), atol=1e-14, rtol=0.)
        self.assertGreater(abs(flux[0, 0]-hll[0, 0]), .1)
        mixed, _ = solve(a, b, n, w, np.array([.25]))
        np.testing.assert_allclose(mixed, .25*flux+.75*hll, atol=1e-14, rtol=0.)

    def test_rotational_and_reversal(self):
        n, w = vector([1., 0., 0.]), vector([0., 0., 0.])
        a = primitive(vector([0., -.3, 0.]), vector([.7, .3, 0.]))
        b = primitive(vector([0., 0., -.3]), vector([.7, 0., .3]))
        flux, _ = solve(a, b, n, w, np.ones(1))
        np.testing.assert_allclose(flux, analytic(a, n, w), atol=1e-14, rtol=0.)
        b[0, 4] = .83
        for forward, reverse in zip(solve(a, b, n, w, np.array([.53])),
                                    solve(b, a, -n, w, np.array([.53]))):
            np.testing.assert_allclose(forward, -reverse, atol=1.e-14, rtol=0.)

    def test_parallel_images_and_invalid_sweeps(self):
        i, j = np.array([0, 0]), np.array([1, 1])
        weight = np.array([1., 3.])
        defect, volume = np.array([.125, -.125]), np.array([.5, .5])
        change, _ = adjust(i, j, weight, defect, volume)
        np.testing.assert_allclose(change, [.03125, .09375], atol=1e-15, rtol=0.)
        with self.assertRaisesRegex(ValueError, "volume sum"):
            adjust(i, j, weight, abs(defect), volume)
        for bad in (weight-1, weight*np.nan):
            with self.assertRaisesRegex(ValueError, "volume inputs"):
                adjust(i, j, bad, defect, volume)

    def test_affine_volume_correction_is_required(self):
        args = grid()
        p, _, volume, _, boost = args[:5]
        finish = volume*(1.+.04*(p[:, 0]-.5))
        v = boost+np.zeros_like(p)
        field = GUIDE+np.zeros_like(p)
        initial = state(volume, v, field)
        expected = state(finish, v, field)
        data = stage(mesh(*args), volume, initial)
        for stages in ([data], [data, data]):
            result = sweep(.001, initial[:, :5], volume, finish, stages)
            row = compare_gas(finish, result, expected)
            self.assertGreater(row["omit_sweep"], .001)
            for k in range(5):
                fault = expected.copy()
                fault[0, k] += 1.e-11
                with self.assertRaisesRegex(ValueError, "gas residual"):
                    compare_gas(finish, result, fault)
            fault = expected.copy()
            fault[1, 4] = 0.
            with self.assertRaisesRegex(ValueError, "gas pressure"):
                compare_gas(finish, result, fault)

    def test_full_update_without_native_prediction(self):
        args = grid(8)
        p, volume, boost = args[0], args[2], args[4]
        grid_ops = Operators.build(*args)
        initial = state(volume, boost+np.zeros_like(p), GUIDE+np.zeros_like(p))
        before = (grid_ops, p, initial[:, :9].copy(), np.zeros(3))
        dt = 2.**-15
        after = (grid_ops, p, dt*boost)
        magnetic, gas = coupled(dt, before, after, boost)
        for i in range(2):
            compare_gas(volume, gas[i], initial)
            measure(magnetic[1+i], initial)
        with self.assertRaises(ValueError):
            coupled(-dt, before, after, boost)


if __name__ == "__main__":
    unittest.main()
