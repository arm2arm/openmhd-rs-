import math
import unittest

import power


class Power(unittest.TestCase):
    def test_partition(self):
        # Deliberately use distinct endpoints and a signed potential.
        start = dict(a=1., eg=2., kd=1.)
        end = dict(a=16., eg=2.625, kd=1.5)
        step = dict(k0=2., drift=1.5, k1=4., wg=0.25, wd=0.5,
                    w0=0.25, w1=0.125, u0=-2., u1=-3., defect=-7.75,
                    gcl=0., incidence=0.)
        x = dict(key="lx", gas=0.375, dm=-0.25, recoil=0., u=-2.)
        y = dict(key="lx", gas=-0.125, dm=0.75, recoil=0., u=-3.)
        parts = power.account(start, end, step, [x], [y])
        self.assertEqual(parts["lx"]["defect"], -7.75)
        for key in ["k0", "drift", "k1", "wg", "wd", "w1", "u0", "defect", "gcl"]:
            with self.assertRaises(ValueError):
                power.account(start, end, dict(step, **{key: step[key]+1e-8}), [x], [y])

    def test_integrated_flux(self):
        cells = [dict(id=i, x=(i % 4)/4, width=0.25,
                      by=power.GUIDE*(1 + [0.25, 0, -0.25, 0][i % 4])) for i in range(36)]
        mode, surface = power.field(cells, 4, "guide")
        self.assertAlmostEqual(mode, math.sqrt(0.5)/math.pi, places=14)
        self.assertAlmostEqual(surface, 0.25/math.sqrt(2), places=14)
        cells[0]["by"] *= 1.01
        with self.assertRaises(ValueError):
            power.field(cells, 4, "guide")

    def test_scalar_is_not_a_physical_field(self):
        a = dict(vx=0., vy=-1., vz=0., bx=0., by=1., bz=0., phi=1.)
        b = dict(a, phi=0.)
        self.assertEqual(power.paired([a], [b]), 0.)
        self.assertAlmostEqual(power.paired([a], [dict(b, bx=3., bz=4.)]), 5.)

    def test_records(self):
        for text in ["STATE a=nan", "STATE a=inf", "STATE a=1 a=1"]:
            with self.assertRaises(ValueError):
                list(power.parse(text))
        with self.assertRaises(ValueError):
            power.take(power.parse("END rss=1"), "STEP")


if __name__ == "__main__":
    unittest.main()
