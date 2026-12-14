"""Independent checks before running the live moving wave."""
import unittest

import numpy as np

from moving import CASES, Planes, Wave, faces, plane_speed, slab_terms, weights
from mesh import Boxes, plane


class MovingTests(unittest.TestCase):
    def close(self, a, b):
        np.testing.assert_allclose(a, b, atol=1e-12, rtol=0., equal_nan=False)

    def test_registered_combinations(self):
        self.assertEqual(len(set(CASES)), 12)
        for case in CASES:
            wave = Wave(case, 1)
            self.assertEqual(wave.p, 16 if "d16" in case else 8)
            self.assertEqual(wave.windows, 2)
        for case in ("fluid-spectral-g8p8", "fluid-linear-g8p8-sub2",
                     "fluid-spectral-g4p8d16-sub2", "fixed-spectral-g4p8-sub2"):
            with self.assertRaises(ValueError):
                Wave(case, 1)

    def test_plane_and_drift_face_counts(self):
        for motion, count, slow_posts in (("fluid", 12, 4), ("drift", 10, 2)):
            q = Wave(motion+"-spectral-g4p8-sub2", 1)
            self.assertEqual(q.post_count(), count*64)
            self.assertEqual(q.face_posts(0, 4), slow_posts)
            self.assertEqual(q.face_posts(0, 1), 4)
            self.assertEqual(q.face_posts(1, 5), 4)

    def test_integrated_weights_and_swept_work(self):
        rng = np.random.default_rng(375)
        for n in (4, 8):
            x = (np.arange(n)+.5)/n
            for m in (8, 16):
                grid = rng.normal(size=(m,)*3)
                a = Planes(x+1/4096, m)
                b = Planes(x+rng.uniform(2, 4, n)/4096, m)
                self.close(a.x, Boxes(n, m, 1/4096).x)
                self.close(b.gather(np.ones_like(grid)), 1.)
                self.close(b.deposit(np.broadcast_to(b.volume, (n,)*3)), 1/m**3)
                self.close(b.area(0), 1/n**2)
                self.close(b.area(1), n*b.volume)
                mass = rng.uniform(.7, 1.3, (n,)*3)/n**3
                self.close(np.sum(b.gather(grid)*mass), np.sum(b.deposit(mass)*grid))
                q = (b.front-a.front)/n**2
                rho = 2*mass/(a.volume+b.volume)
                psi = .5*(a.gather(grid)+b.gather(grid))
                shape, motion = slab_terms(q, a.slab(grid, b.front), rho, psi)
                direct = np.sum(mass*(b.gather(grid)-a.gather(grid)))
                swept = -.5*np.sum(q*(rho+plane(rho, 0, 1))*(plane(psi, 0, 1)-psi))
                self.close(shape, direct)
                self.close(motion, direct+swept)
                # The changing mean volume must contribute for this fixture.
                naive = np.sum(q*(rho-plane(rho, 0, 1))*a.slab(grid, b.front))
                self.assertGreater(abs(shape-naive), 1e-9)

    def test_lloyd_centroids_and_sound_speed_bound(self):
        x = (np.arange(4)+.5)/4
        gas = np.zeros((64, 10))
        gas[:, 0] = gas[:, 8] = 1/64
        gas[:, 9] = 1.
        gas[:, 1] = np.tile([.1, .2, .1, .2], 16)/64
        self.close(plane_speed(x, gas, 1/256), .15)
        gas[:, 9] = 1e-6
        cap = .1*np.sqrt(5e-6/9)
        self.close(plane_speed(x, gas, 1/256), [.1+cap, .2-cap]*2)

    def test_reject_crossings_and_wrong_sweeps(self):
        x = (np.arange(4)+.5)/4
        box = Planes(x, 8)
        with self.assertRaises(ValueError):
            faces(x[::-1])
        with self.assertRaises(ValueError):
            weights(np.array([0., .5, .5]), 8)
        with self.assertRaises(ValueError):
            box.slab(np.zeros((8,)*3), box.front+1/8)
        wave = Wave("fluid-spectral-g4p8-sub2", 1)
        wave.swept = np.full(4, 1/8192)
        flux = np.zeros((64, 3, 6))
        flux[:, 0, 0] = wave.swept[0]
        wave.sweep(flux)
        flux[13, 0, 0] *= -1
        with self.assertRaises(ValueError):
            wave.sweep(flux)


if __name__ == "__main__":
    unittest.main()
