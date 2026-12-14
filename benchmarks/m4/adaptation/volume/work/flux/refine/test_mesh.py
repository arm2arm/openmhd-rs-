"""Check the larger independent force replay before evolving any refined case."""
from pathlib import Path
import sys
import unittest

import numpy as np

from mesh import Boxes, Points, coordinate, fourier, interpolate, plane, slab_work, solve

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modes
from sweep import initial_rate


class ForceTests(unittest.TestCase):
    def close(self, a, b):
        np.testing.assert_allclose(a, b, atol=1e-12, rtol=0., equal_nan=False)

    def test_old_fourier_sum_on_shifted_3d_sources(self):
        # Break plane symmetry and translate some particles across the seam.
        rng = np.random.default_rng(451)
        gas = (.75+rng.random((64, 1)))/64
        dm = np.column_stack(((.6+rng.random(64))/64, (coordinate(4)+rng.normal(0., .04, (64, 3))) % 1))
        for rule in ("spectral", "constant", "linear"):
            ref = modes.solve(gas.tolist(), dm.tolist(), 1/1024, rule)
            got = solve(gas, dm, 4, 4, 1/1024, rule)
            for k in ("pd", "pg"):
                self.close(got[k].ravel(), ref[k])
            for k in ("u", "a"):
                for name, value in ref[k].items():
                    self.close(got[k][name], value)

    def test_transpose_and_slab_identity(self):
        rng = np.random.default_rng(893)
        for n in (4, 8):
            for m in (8, 16):
                rho = rng.random((n,)*3)
                grid = rng.normal(size=(m,)*3)
                a, b = [Boxes(n, m, d) for d in (1/4096, 3/4096)]
                self.close(a.gather(np.ones_like(grid)), 1.)
                self.close(a.deposit(np.ones_like(rho)), (n/m)**3)
                self.close(np.sum(a.gather(grid)*rho), np.sum(a.deposit(rho)*grid))
                pkt = [dict(box=box, pd=grid, gas=rho.reshape(-1, 1)/n**3) for box in (a, b)]
                for rule in ("constant", "linear"):
                    shape, motion = slab_work(*pkt, b.d-a.d, 1., rule)
                    left, right = a.gather(grid), b.gather(grid)
                    mean = .5*(left+right)
                    direct = np.sum((right-left)*rho)/n**3
                    moving = -(b.d-a.d)*np.sum(interpolate(rho, 0, rule)*(plane(mean, 0, 1)-mean))/n**2
                    self.close(shape, direct)
                    self.close(motion, direct+moving)
                with self.assertRaises(ValueError):
                    a.slab(grid, 1/m)

    def test_analytic_first_instant(self):
        for n in (4, 8):
            rho = 1+.12*np.sinc(1/n)*np.sin(2*np.pi*(coordinate(n)[:, 0]+.5/n))
            for m in (8, 16):
                pm = fourier(m)
                x = coordinate(m)[:, 0]
                field = pm.potential(((1+.25*np.cos(2*np.pi*x))/m**3).reshape((m,)*3))
                self.close(field.ravel(), -.25/np.pi*np.cos(2*np.pi*x))
                a = dict(box=Boxes(n, m, 0.), pd=field, gas=rho[:, None]/n**3)
                for rule in ("constant", "linear"):
                    self.close(slab_work(a, a, 1., 1/8, rule)[1], initial_rate(n, m, rule))

    def test_diagonal_and_periodic_force(self):
        x = np.array([[.999, .11, .9375]])
        for m in (8, 16):
            p, pm = Points(x, m), fourier(m)
            mass = np.array([.7])
            grid = p.deposit(mass)
            phi = pm.potential(grid)
            self.close(pm.acceleration(phi, p), 0.)
            self.close(p.diagonal(pm.kernel, mass), .5*np.sum(grid*phi))


if __name__ == "__main__":
    unittest.main()
