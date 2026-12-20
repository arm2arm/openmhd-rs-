"""Analytic and error controls for the periodic force reference."""
from itertools import product
import unittest

import numpy as np

from reference import (TAU, acceleration, continuum, grid, half_modes, particle_cic,
                       transform, triangles)
from live_initial import polyhedron


class Force(unittest.TestCase):
    def test_irregular_periodic_cells(self):
        points = np.array(list(product(np.arange(3)/3, repeat=3)))
        sites = (points+.01*np.sin(np.arange(81).reshape(-1, 3))) % 1
        xyz = list(map(tuple, sites))
        volumes = np.array([triangles(polyhedron(p, xyz))[0] for p in xyz])
        self.assertAlmostEqual(volumes.sum(), 1.)
        k = half_modes(4)
        moments, error = continuum(sites, volumes, points, k)
        self.assertLess(error, 1e-12)
        acceleration(k, moments, np.r_[volumes, volumes], len(sites))
        with self.assertRaisesRegex(ValueError, "Voronoi volume"):
            continuum(sites, volumes+.001, points, k)

    def test_cube_transform_including_aligned_faces(self):
        sites = list(product(np.arange(4)/4, repeat=3))
        cell = triangles(polyhedron(sites[0], sites))
        self.assertAlmostEqual(cell[0], 1/64)
        for side in (4, 8, 16):
            k = half_modes(side)
            self.assertEqual(len(k)*2, (side-1)**3-1)
            truth = np.prod(np.sinc(k/4), axis=1)
            np.testing.assert_allclose(transform(cell, k, 24), truth, atol=1e-12, rtol=0.)
        with self.assertRaisesRegex(ValueError, "zero mode"):
            transform(cell, np.zeros((1, 3)), 24)

    def test_single_cosine_and_nyquist(self):
        n = 4
        points = np.indices((n, n, n))[::-1].reshape(3, -1).T/n
        theta = TAU*points[:, 0]
        m = (1+.2*np.cos(theta)+.1*np.cos(2*theta))/n**3
        k = half_modes(n)
        weights = particle_cic(points, n)
        full, modes = grid(weights, m, n, k)
        np.testing.assert_allclose(modes, np.exp(1j*TAU*(points@k.T)), atol=1e-13)
        direct = acceleration(k, modes, m, len(points)//2)
        truth = np.zeros_like(full)
        truth[:, 0] = -.4*np.sin(theta)
        for force in (full, direct[2], direct[0]+direct[1]):
            np.testing.assert_allclose(force, truth, atol=1e-12)

    def test_periodic_assignment_and_reciprocity(self):
        points = np.array([[.09, .7, .99], [.33, .01, .5]])
        k = half_modes(8)
        m = np.array([2., 3.])
        weights = particle_cic(points, 8)
        np.testing.assert_allclose(weights, particle_cic(points+1, 8), atol=1e-14)
        full, modes = grid(weights, m, 8, k)
        direct = acceleration(k, modes, m, 1)
        self.assertGreater(np.max(np.abs(full)), 0.)
        for field in [full, direct[2]]:
            np.testing.assert_allclose(m@field, 0., atol=1e-12)
        np.testing.assert_allclose(direct[0, 0], 0., atol=1e-12)
        np.testing.assert_allclose(direct[1, 1], 0., atol=1e-12)


if __name__ == "__main__":
    unittest.main()
