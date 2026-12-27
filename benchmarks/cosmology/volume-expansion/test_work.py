"""Small signed examples for replaying the source ledger."""
import unittest

import work as w


def point(x, mass=1., phi=0., owner=0):
    return dict(id=owner, x=x, y=0., z=0., cx=x/2, cy=0., cz=0.,
                qx=3., qy=0., qz=0., mass=mass, phi=phi)


class Work(unittest.TestCase):
    def test_signed_paths(self):
        left, right = [point(.875, 2.)], [point(.125, 1.)]
        args = (left, right, [point(2.)], [point(3.)], .5, 1.)
        self.assertEqual(w.path(*args, w.v.XYZ), (.625, .625))
        self.assertEqual(w.path(*args, w.CENTRE), (-.9375, .9375))
        for bad in ([point(.375)], [point(.125, owner=1)], [], [point(.125), point(.5)]):
            with self.assertRaises(ValueError):
                w.path(left, bad, *args[2:], w.v.XYZ)

    def test_binding(self):
        mass = dict(gas=[point(0., 2.)], dm=[point(0.)])
        field = dict(gas=[point(0., phi=-4.)], dm=[point(0., phi=-6.)])
        self.assertEqual(w.binding(mass, field, -7., -3.), dict(gas=-3., mixed=-2., dm=-2.))
        with self.assertRaises(ValueError):
            w.binding(mass, field, -6.99, -3.)

    def test_direction(self):
        x, y = [point(0.), point(0.)], [point(0., .75), point(0., 1.25)]
        g, h = [point(0., phi=2.), point(0., phi=4.)], [point(0., phi=1.), point(0., phi=5.)]
        self.assertEqual(w.transported(x, y, g, h, .5, 1.), -.625)
        self.assertEqual(w.transported(y, x, h, g, 1., .5), .625)
        self.assertEqual(w.transported(x, x, g, h, .5, 1.), 0.)

    def test_point_impulses(self):
        # q0=3, g0=2, g1=-1, and m=2. Work from endpoint kinetic energies.
        for a, b, k0, k1 in ((1., 1., .125, .125), (.25, .5, .04, .05)):
            step = dict(k0=k0, k1=k1, drift=.25)
            first, second = w.kick_terms([point(0., 2.)], [point(2.)], [point(-1.)], a, b, step)
            half = 3+2*k0
            work = (half-k1)**2-9
            line = (2*a-b)*.25*half
            self.assertAlmostEqual(first+second, work-line)
            self.assertEqual(first == 0., a == b)

    def test_telescope(self):
        # Changing the location of the gas site only moves work between two terms.
        left = w.parts(4., 1., 2., 1., .75, .25, -5., .25)
        right = w.parts(4., 1., 2., .5, .75, .25, -5., .25)
        self.assertEqual(left, dict(mechanical=.25, gas_path=1., dm_path=.25, binding_path=-1.25))
        self.assertEqual(left["gas_path"]-right["gas_path"], right["binding_path"]-left["binding_path"])
        with self.assertRaises(ValueError):
            w.parts(4., 1., 2., 1., .75, .25, -5., .2)


if __name__ == "__main__":
    unittest.main()
