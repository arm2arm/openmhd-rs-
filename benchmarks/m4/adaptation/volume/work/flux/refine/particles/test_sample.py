"""Independent controls before changing the particle lattice on the coupled wave."""
import unittest

import numpy as np

from sample import CASES, SampleReplay, diagonal, predict
from mesh import Points, coordinate, fourier, solve


def opening(trial):
    x = coordinate(8)[:, 0]+.5/8
    wave = np.sinc(1/8)*np.sin(2*np.pi*x)
    rho, v = 1+.12*wave, .125-.06*wave
    gas = np.zeros((512, 10))
    gas[:, :2] = np.column_stack((rho, rho*v))/512
    gas[:, 4] = (1.5+.5*rho*v**2+.5*.25**2)/512
    gas[:, 8], gas[:, 9] = 1/512, 1.
    dm = np.zeros((trial.p**3, 13))
    dm[:, 1:4] = coordinate(trial.p)
    dm[:, 0] = (1+.25*np.cos(2*np.pi*dm[:, 1]))/len(dm)
    return solve(gas, dm, trial.n, trial.m, 0., trial.rule)


class SamplingTests(unittest.TestCase):
    def test_all_lattices(self):
        self.assertEqual(len(set(CASES)), 24)
        samples = {8: set(), 16: set()}
        for name in CASES:
            with self.subTest(case=name):
                trial = SampleReplay(name, 1)
                result = trial.initial(opening(trial))
                samples[trial.p].add(result["particle_hash"])
                a, b, c, _, _ = predict(trial.m, trial.p, trial.rule)
                self.assertAlmostEqual(result["gas"], abs(1-a), delta=1e-12)
                self.assertAlmostEqual(result["particles"], np.hypot(1-b, c), delta=1e-12)
        self.assertEqual([len(s) for s in samples.values()], [1, 1])
        self.assertTrue(samples[8].isdisjoint(samples[16]))
        self.assertLess(predict(16, 16, "linear")[-1], 0.)
        self.assertGreater(predict(16, 8, "linear")[-1], 0.)

    def test_changed_particle(self):
        trial = SampleReplay("drift-linear-g8p16d16-sub2", 1)
        f = opening(trial)
        with self.assertRaisesRegex(ValueError, "particle count"):
            trial.initial(dict(f, dm=f["dm"][:512]))
        f["dm"][0, 0] *= 2.
        with self.assertRaisesRegex(ValueError, "initial particles"):
            trial.initial(f)

    def test_wrong_force(self):
        trial = SampleReplay("drift-spectral-g8p8d16-sub2", 1)
        f = opening(trial)
        f["a"]["dg"][1, 0] += 1e-6
        with self.assertRaisesRegex(ValueError, "particle harmonics"):
            trial.initial(f)

    def test_wrong_clock(self):
        with self.assertRaisesRegex(ValueError, "registered sampling"):
            SampleReplay("drift-linear-g8p16d16", 1)
        trial = SampleReplay("drift-linear-g8p16d16-sub2", 1)

        class FirstSeries:
            def take(self, tag):
                return [0, 4, 1024, 0.]

        trial.trace = FirstSeries()
        with self.assertRaisesRegex(ValueError, "two gas clocks"):
            trial.transfers(0)

    def test_diagonal_including_wrap_and_knots(self):
        rng = np.random.default_rng(8143)
        p = rng.random((137, 4))
        p[:, 0] /= p[:, 0].sum()
        p[:3, 1:] = [[0., 0., 0.], [.5, .125, .375], [.99999, .99999, .00001]]
        for m in (8, 16):
            ref = Points(p[:, 1:4], m).diagonal(fourier(m).kernel, p[:, 0])
            self.assertAlmostEqual(diagonal(m, p), ref, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
