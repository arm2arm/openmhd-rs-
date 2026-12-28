from types import SimpleNamespace
import unittest

from check_surface import Grid
from seam import LIMIT, bound, catalogue, optimum


class Seam(unittest.TestCase):
    def test_interior_maximum(self):
        pair = (1., .5, 1., -.5, 1.)
        self.assertEqual(optimum(*pair), (.5, .25, .5))
        self.assertEqual(bound([pair], .3)["verdict"], "excluded")
        self.assertEqual(bound([pair], .25+LIMIT/2)["verdict"], "unresolved")

    def test_saturated(self):
        pair = (2., 4., 1., -1., 1.)
        self.assertEqual(optimum(*pair), (3., .75, 1.))
        reverse = (1., -1., 2., 4., -1.)
        self.assertEqual(optimum(*reverse), (3., .75, -1.))
        row = bound([pair, reverse], 2.625)
        self.assertEqual(row["verdict"], "feasible")
        self.assertAlmostEqual(row["factor"], .5)
        self.assertLess(row["error"], LIMIT)

    def test_no_capacity(self):
        self.assertEqual(bound([(1., 0., 1., 0., 0.), (1., -2., 1., 3., 1.)], .1)["capacity"], 0.)
        with self.assertRaises(ValueError):
            optimum(0., 1., 1., -1., 1.)

    def test_orthogonal_edges(self):
        grid = Grid(8, 32, 1/256, cube=True)
        cells = [SimpleNamespace(q=(2., 0., 0., 0., 2.), g=(0., 0., 0.)) for _ in grid.arms]
        cells[0].g = (1., 2., 3.)
        rows = catalogue(grid, cells)
        self.assertEqual(len(rows), 192)
        self.assertEqual(sorted(row[-1] for row in rows if row[-1]), [1/512, 2/512, 3/512])
        grid.faces.append((0, 7, -1, 0, 0))
        with self.assertRaises(ValueError):
            catalogue(grid, cells)


if __name__ == "__main__":
    unittest.main()
