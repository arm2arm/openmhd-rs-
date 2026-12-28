"""Small signed-work examples independent of the Rust solver."""
import math
from types import SimpleNamespace
import unittest

import audit


class Projection(unittest.TestCase):
    def test_domain(self):
        for inputs in [(0, 0, 1), (1, -1, 1), (1, 1, 0), (1, 0, 5), (1, math.nan, 2)]:
            with self.assertRaises(ValueError):
                audit.root(*inputs)
        self.assertAlmostEqual(audit.root(1, 0, 4), 2)
        self.assertAlmostEqual(audit.root(2, 1, 3), 1)

    def test_multiplier_and_work(self):
        self.assertEqual(audit.check_scale(.25, .375, .25, .5, .25), (0., 0.))
        for scale, closing in [(.6, .25), (.5, .2), (math.nan, .25), (.5, math.nan)]:
            with self.assertRaises(ValueError):
                audit.check_scale(.25, .375, .25, scale, closing)

    def test_exchange(self):
        # A quarter of a mass and an eighth of momentum move from cell 0
        # to 1. The raw potential drop is 2. The opening work is 1/4.
        def cell(m, p, g):
            return audit.surface.Cell((m, p, 0., 0., 2.), (0., 0., 0.), (g, 0., 0.))
        start = [cell(1., 0., 1.), cell(1., 0., -1.)]
        end = [cell(.75, .5625, 1.), cell(1.25, -.6875, -1.)]
        work = audit.iso.Work(-1., (-1., -3.), (.125, .125), (.1171875, .1328125), (.25, .25))
        faces = {(0, 1): ((.25, .125, 0., 0., 0.), .25, 0.)}
        args = start, end, work, work, faces, SimpleNamespace(dt=1., volume=.5)
        scaled, probe = audit.projection(*args, .5)
        self.assertEqual((probe["a"], probe["b"], probe["target"]), (.25, .375, .25))
        self.assertEqual(probe["correction"]/probe["impulse"], .25)
        self.assertEqual(probe["heat"], 0.)
        self.assertEqual(probe["entropy"], 0.)
        self.assertEqual(end[0].g[0], 1.)
        self.assertEqual(scaled[0].g[0], .5)
        with self.assertRaises(ValueError):
            audit.projection(*args, 1.)
        faces[(0, 1)] = ((.25, -.125, 0., 0., 0.), .25, 0.)
        with self.assertRaises(ValueError):
            audit.projection(*args, .5)

    def test_kick_entropy(self):
        cell = audit.surface.Cell((1., 1., 0., 0., 2.), (0., 0., 1.), (1., 0., 0.))
        for opening, ratio in [(True, 1.25), (False, 1/.75)]:
            self.assertAlmostEqual(audit.thermal_kick(cell, 1., .25, opening), 1.5*math.log(ratio))
        with self.assertRaises(ValueError):
            audit.thermal_kick(cell, 1., 1., False)

    def test_each_step(self):
        steps = [dict(heat=0., entropy=0.)]*2
        self.assertFalse(audit.verdict(steps, [0., -audit.LIMIT/2, 1.])[1])
        self.assertTrue(audit.verdict(steps, [0., -2*audit.LIMIT, 1.])[1])
        for key in ("heat", "entropy"):
            bad = [dict(step, **{key: .6*audit.LIMIT}) for step in steps]
            self.assertTrue(audit.verdict(bad, [0., 0., 1.])[1])
        with self.assertRaises(ValueError):
            audit.verdict(steps, [0., 1.])

    def test_density_normalization(self):
        cells = [SimpleNamespace(q=(m,)) for m in (1., 1., 1., 3.)]
        self.assertEqual(audit.contrast(cells), 2.)


if __name__ == "__main__":
    unittest.main()
