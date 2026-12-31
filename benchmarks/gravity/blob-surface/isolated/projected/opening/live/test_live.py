"""Small signed examples for the independent live reader."""
import unittest

import check


class Reader(unittest.TestCase):
    def setUp(self):
        def cell(m, a):
            return check.surface.Cell((m, 0., 0., 0., 1.), (0., 0., 0.), (a, 0., 0.))
        self.start = [cell(1., 4.), cell(2., -2.)]

    def test_inventory(self):
        grid = check.surface.Grid(8, 32, 1/256, cube=True)
        pairs = check.opposite(grid)
        self.assertEqual(len({(cell, k) for i, j, k in pairs for cell in (i, j)}), 384)
        self.assertIn((0, 7, 0), pairs)
        self.assertIn((0, 448, 2), pairs)

    def test_half(self):
        shift = check.half_difference(self.start, 0, 1, 0)/2
        opened = check.modify(self.start, [(0, 1, 0, shift)])
        self.assertEqual([x.g[0] for x in opened], [2., -1.])
        self.assertEqual([x.g[0] for x in self.start], [4., -2.])

    def test_reconstruction(self):
        opened = check.modify(self.start, [(0, 1, 0, 2.)])
        faces = {(0, 1): ((0., .25, 0., 0., 0.), 0., 0.)}
        endpoint = [c._replace(q=(c.q[0], 91., 92., 93., 1.)) for c in self.start]
        result = check.raw_momentum(opened, endpoint, faces, .5)
        self.assertEqual([c.q[1:4] for c in result], [(1.25, 0., 0.), (-1.25, 0., 0.)])

    def test_capacity(self):
        pairs = [(1., 2., 1., -2., 1.)]
        self.assertAlmostEqual(check.closing(pairs, 1.75, (1.75, 3., .5), .5)["factor"], .5)
        for d, c, x in [(0., 3., 0.), (3., 3., 1.), (1.75, 4., .5), (1.75, 3., .4)]:
            with self.assertRaises(ValueError):
                check.closing(pairs, d, (d, c, x), x)

    def test_trace(self):
        trace = ["saving 1 2 .3", "accepted 1", "Error: no capacity"]
        self.assertEqual(check.records(trace, False), [(1., 2., .3)])
        for lines in (trace[:-1], trace, ["accepted 1"], list(reversed(trace))):
            with self.assertRaises(ValueError):
                check.records(lines, True)
