"""Direct pressure-free PM checks on a prescribed mode and on two points."""
from math import pi
import unittest

import numpy as np

from reference import half_modes, particle_cic, grid
from replay_band import potential


class BandMath(unittest.TestCase):
    def test_sinusoidal_potential_with_node_centered_sources(self):
        n = 6
        points = np.indices((n, n, n))[::-1].reshape(3, -1).T/n
        theta = 2*pi*points[:, 0]
        mass = (1+.2*np.cos(theta)+.25*np.cos(2*theta))/n**3
        k = half_modes(3)
        _, rows = grid(particle_cic(points, n), mass, n, k)
        for power in (0, 2):
            coeff = rows/np.prod(np.sinc(k/n)**power, axis=1)
            energy, diagonal, phi = potential(k, coeff, mass, len(points))
            gain = (pi/3)**(2*power)
            self.assertAlmostEqual(energy, -gain*.2**2/(4*pi))
            self.assertEqual(diagonal, 0)
            np.testing.assert_allclose(phi, -gain*.2*np.cos(theta)/pi, atol=1e-12)

    def test_two_point_mass_derivative_excludes_self(self):
        k = half_modes(8)
        points = np.array([[.09, .7, .99], [.33, .01, .5]])
        _, rows = grid(particle_cic(points, 8), np.array([2., 3.]), 8, k)
        coeff = rows/np.prod(np.sinc(k/8)**2, axis=1)
        u, d, phi = potential(k, coeff, np.array([2., 3.]), 0)
        self.assertAlmostEqual(u-d, 2*phi[0])
        self.assertAlmostEqual(u-d, 3*phi[1])
        self.assertGreater(abs(u-d), 1e-3)
        u, d, phi = potential(k, coeff[:1], np.array([2.]), 0)
        self.assertAlmostEqual(u, d)
        self.assertAlmostEqual(phi[0], 0.)


if __name__ == "__main__":
    unittest.main()
