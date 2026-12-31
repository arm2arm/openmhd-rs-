"""Small analytic checks independent of the Rust benchmark."""
import unittest

import measure as m


class Reader(unittest.TestCase):
    def test_faces(self):
        grid = m.surface.Grid(8, 32, 1/256, cube=True)
        phi = [i % 8 + 2*(i//8 % 8) + 4*(i//64) for i in range(512)]
        g = m.gradient(grid, phi)
        self.assertEqual(g[0], [24., 48., 96.])
        self.assertEqual(g[-1], [24., 48., 96.])
        self.assertEqual(g[73], [-8., -16., -32.])
        self.assertTrue(all(v == [0., 0., 0.] for v in m.gradient(grid, [7.]*512)))

    def test_unequal(self):
        cells = [m.surface.Cell((s, 0., 0., 0., 2.), (0., 0., 0.), (a, 0., 0.))
                 for s, a in [(1., 3.), (3., -1.)]]
        ref = [(1., 0., 0.), (-1., 0., 0.)]
        pair = (0, 1, 0)
        shift = m.reduced(cells, 0, 1)*m.error(cells, ref, *pair)
        new = m.check.modify(cells, [(*pair, shift)])
        self.assertEqual(shift, 1.5)
        self.assertEqual(m.mismatch_terms([pair], cells, new, ref, .5), (.75, 0.))
        self.assertEqual(new[0].g[0]+3*new[1].g[0], 0.)

    def test_clipped(self):
        self.assertEqual(m.project((2., 8., 2., 0., 1.), 2., .5), (1., 3.5, 1))
        self.assertEqual(m.project((2., -4., 2., 0., -2.), -1., .5), (-1.5, 1.875, 0))
        self.assertEqual(m.project((2., 8., 2., 0., 1.), 2., 3.), (0., 0., 1))

    def test_unsupported(self):
        for delta, x in [(1., 0.), (1., float("nan")), (2., .5), (3., .5)]:
            with self.assertRaises(ValueError):
                m.project((2., 4., 2., 0., 2.), delta, x)

    def test_no_saving(self):
        self.assertEqual(m.project((2., 2., 2., 0., -2.), 3., .5), (0., 0., 1))

    def test_joint_fraction(self):
        cells = [m.surface.Cell((s, 0., 0., 0., 2.), (0., 0., 0.), (a, b, 0.))
                 for s, a, b in [(1., 4., 0.), (3., -2., 1.)]]
        cap = m.check.half_difference(cells, 0, 1, 0)
        self.assertEqual(cap, 5.)
        for frac in (0., .25, .5, .75, 1.):
            new = m.check.modify(cells, [(0, 1, 0, frac*cap)])
            self.assertAlmostEqual(new[0].g[0] - new[1].g[0], 6. - 20./3*frac, places=14)
            self.assertAlmostEqual(new[0].q[0]*new[0].g[0] + new[1].q[0]*new[1].g[0], -2., places=14)
            for left, right in zip(cells, new):
                self.assertEqual(left.q[1:], right.q[1:])
                self.assertEqual(left.q[4], right.q[4])
