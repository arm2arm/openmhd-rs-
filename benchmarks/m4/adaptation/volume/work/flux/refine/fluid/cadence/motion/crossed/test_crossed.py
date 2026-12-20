"""Controls for the independent, three-axis gravity replay."""
import unittest

import numpy as np

from crossed import Crossed
from product import Product, rates
from moving import Planes, plane, plane_speed


class Tests(unittest.TestCase):
    def setUp(self):
        self.x = (np.arange(8)+.5)/8
        self.regular = np.tile(self.x[:, None], (1, 3))
        self.perturbed = self.regular+.01*np.sin(2*np.pi*self.regular+[0., 1., 2.])
        self.field = np.random.default_rng(42).standard_normal((16,)*3)

    def test_longitudinal_limit(self):
        x = self.regular.copy()
        x[:, 0] = self.perturbed[:, 0]
        old, new = Planes(x[:, 0], 16), Product(x, 16)
        np.testing.assert_allclose(new.gather(self.field), old.gather(self.field), atol=1e-14)
        gas = np.zeros((512, 10))
        gas[:, 0] = gas[:, 8] = new.volume.ravel()
        gas[:, 1] = gas[:, 0]*np.tile(x[:, 0]**2, 64)
        gas[:, 9] = 1.
        v = rates(x, gas, 1/512, True)
        np.testing.assert_allclose(v[:, 0], plane_speed(x[:, 0], gas, 1/512), atol=1e-12)
        np.testing.assert_allclose(v[:, 1:], 0., atol=1e-12)

    def test_transpose_and_integral(self):
        a, b = Product(self.regular, 16), Product(self.perturbed, 16)
        mass = np.random.default_rng(51).random((8,)*3)/512
        self.assertAlmostEqual(np.sum(b.deposit(mass)*self.field),
                               np.sum(mass*b.gather(self.field)), places=14)
        self.assertAlmostEqual(np.sum(b.deposit(mass)), mass.sum(), places=14)
        np.testing.assert_allclose(b.deposit(b.volume), 1/16**3, atol=1e-16, rtol=0.)
        direct = b.volume*b.gather(self.field)-a.volume*a.gather(self.field)
        np.testing.assert_allclose(a.change_integral(b, self.field), direct, atol=1e-17, rtol=0.)

    def test_signed_volumes_and_subdivision(self):
        a, b = Product(self.regular, 16), Product(self.perturbed, 16)
        mid = Product(.5*(self.regular+self.perturbed), 16)
        sweep = a.sweep(b)
        for k in range(3):
            self.assertLess(sweep[..., k].min(), 0.)
            self.assertGreater(sweep[..., k].max(), 0.)
        delta = sum(q-plane(q, k, -1) for k, q in enumerate(np.moveaxis(sweep, -1, 0)))
        np.testing.assert_allclose(delta, b.volume-a.volume, atol=1e-17, rtol=0.)
        np.testing.assert_allclose(sweep, -b.sweep(a), atol=1e-17, rtol=0.)
        np.testing.assert_allclose(sweep, a.sweep(mid)+mid.sweep(b), atol=1e-17, rtol=0.)

    def test_controls_cannot_be_substituted(self):
        for group, label in [("fluid-spectral-g8p16", "B"), ("cross-advect-spectral-g8p16", "A"),
                             ("crossb-fluid-spectral-g4p8", "B"), ("cross-fluid-spectral-g8p16", "E")]:
            with self.assertRaises(ValueError):
                Crossed(group, label)
        gas = Crossed("cross-fluid-spectral-g8p16", "B")
        magnetic = Crossed("crossb-fluid-spectral-g8p16d16", "D")
        self.assertEqual((gas.windows, magnetic.windows, magnetic.paths), (1, 2, 1))
        self.assertEqual((gas.mean[0], magnetic.mean[0], magnetic.p), (0., .25, 16))


if __name__ == "__main__":
    unittest.main()
