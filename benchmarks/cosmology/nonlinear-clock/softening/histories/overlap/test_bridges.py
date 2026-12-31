import unittest

from bridges import contacts


class Bridges(unittest.TestCase):
    def test_periodic(self):
        points = {1: (99.875, 0., 0.), 2: (.125, 0., 0.)}
        self.assertEqual(contacts({1}, {2}, points, lambda i: [1, 2]),
                         dict(closest=(1, 2), distance=.25, direct=1, chain=[1, 2]))

    def test_indirect(self):
        points = {1: (0., 0., 0.), 2: (.5, 0., 0.)}
        graph = {1: [5, 4], 4: [2, 1], 5: [1, 2]}
        self.assertEqual(contacts({1}, {2}, points, graph.get)["chain"], [1, 4, 2])
        self.assertIsNone(contacts({1}, {2}, points, lambda i: [i])["chain"])

    def test_sets(self):
        points = {1: (0., 0., 0.), 2: (0., 0., 0.), 3: (.25, 0., 0.)}
        self.assertEqual(contacts({2, 1}, {3}, points, lambda i: [3, 1, 2]),
                         dict(closest=(1, 3), distance=.25, direct=2, chain=[1, 3]))
        with self.assertRaises(ValueError):
            contacts({1}, {1}, points, lambda i: [])


if __name__ == "__main__":
    unittest.main()
