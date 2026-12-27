"""Synthetic material-balance controls, one method per REANA workflow."""
from collections import namedtuple
import math
import unittest

import exchange as e


Layer = namedtuple("Layer", "x q m p h internal")
Load = namedtuple("Load", "pressure left right")


def constant(speed):
    return [Layer(i/4, speed, .5, 2., .25, .75) for i in range(4)]


def accelerated():
    old, new = constant(0.), constant(.25)
    new = [u._replace(x=u.x+1/64) for u in new]
    return e.step(old, new, .125, .25, [Load(2., .25, .25)]*4)


class Exchange(unittest.TestCase):
    def test_acceleration(self):
        part = accelerated()
        whole = e.integrate(part, 0, 4)
        self.assertAlmostEqual(whole["momentum"]["gravity"], .5)
        self.assertAlmostEqual(whole["energy"]["storage"], .0625)
        self.assertAlmostEqual(whole["energy"]["gravity"], .0625)
        self.assertEqual(whole["production"], 0.)
        self.assertLess(max(part["worst"].values()), 1e-14)

    def test_material_traction(self):
        old = [u._replace(p=p, internal=.375*p) for u, p in zip(constant(0), (1., 3., 1., 1.))]
        # Static layers. Gravity loads on the second layer cancel its excess
        # pressure on both nodes, with no change in volume or energy.
        loads = [Load(1., 0., 0.), Load(3., 2., -2.), Load(1., 0., 0.), Load(1., 0., 0.)]
        part = e.step(old, old, .125, .125, loads)
        q = e.integrate(part, 0, 2)["momentum"]
        self.assertAlmostEqual(q["reversible"], -.25)
        self.assertAlmostEqual(q["inertia"], .25)
        self.assertAlmostEqual(q["storage"], 0.)

    def test_compressive_heat(self):
        u = constant(0.)[0]
        for dh in (-.03125, .03125):
            h, dt = u.h+dh, .25
            r = (u.h/h)**(2/3)
            extra = max(-dh/dt, 0.)**2*u.m/((u.h+h)/2)
            v = u.internal*r-2*r*extra*dh/(1+r)
            cell = u._replace(h=h, p=(2/3)*v/h, internal=v)
            rev, visc, production, _, _ = e.pressures(u, cell, dt)
            self.assertAlmostEqual(rev, u.internal*(1-r)/dh)
            self.assertAlmostEqual(visc, 2*r*extra/(1+r))
            self.assertAlmostEqual(production, u.m*math.log(v/(u.internal*r)))
            self.assertEqual(production > 0, dh < 0)

    def test_reindex(self):
        part = accelerated()
        for sign in (-1, 1):
            values = e.moving([part], (1, 3), (2, 3), sign)
            self.assertAlmostEqual(values["momentum"]["reindex"], -.125*sign)
            self.assertAlmostEqual(values["energy"]["reindex"], -.765625)
            self.assertAlmostEqual(values["momentum"]["storage"], .125*sign)
            self.assertAlmostEqual(values["energy"]["storage"], -.734375)

    def test_invalid_load_or_state(self):
        old = constant(0.)
        for bad in [Load(2., .01, 0.), Load(2., math.nan, 0.), Load(1.9, 0., 0.)]:
            with self.assertRaises(ValueError):
                e.step(old, old, .125, .125, [bad]+[Load(2., 0., 0.)]*3)
        for key in ("m", "h", "q", "internal", "p", "x"):
            with self.assertRaises(ValueError):
                state = [old[0]._replace(**{key: .1})]+old[1:]
                e.step(old, state, .125, .125, [Load(2., 0., 0.)]*4)

    def test_time_pool(self):
        empty = dict(amount=0, center=None, rms=None)
        self.assertEqual(e.pooled([empty]), empty)
        a = dict(amount=1, center=.125, rms=.0625)
        b = dict(amount=3, center=.375, rms=.0625)
        result = e.pooled([a, empty, b])
        self.assertEqual(result["center"], .3125)
        self.assertAlmostEqual(result["rms"], .125)
        self.assertEqual(result["amount"], 4)

    def test_disconnected(self):
        part = accelerated()
        with self.assertRaises(ValueError):
            e.moving([part, part], (0, 1), (0, 1), 1)
        with self.assertRaises(ValueError):
            e.integrate(part, -1, 1)


if __name__ == "__main__":
    unittest.main()
