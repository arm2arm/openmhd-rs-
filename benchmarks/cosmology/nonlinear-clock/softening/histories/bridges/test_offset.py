import unittest

from offset import shifted, when


class Offset(unittest.TestCase):
    def test_seam(self):
        x = {0: (99.875, 0., 0.), 1: (.375, 0., 0.)}
        dx = {0: (.25, 0., 0.), 1: (0., 0., 0.)}
        row = shifted(x, dx, 1., {0}, {1}, (0, 1))
        self.assertTrue(row["joined"])
        self.assertEqual(row["separation"], .25)

    def test_choices(self):
        x = {0: (1., 0., 0.), 1: (1.125, 0., 0.)}
        dx = {0: (.25, 0., 0.), 1: (0., 0., 0.)}
        self.assertEqual(when(x, dx, (0, 1), True), .5)
        self.assertEqual(when(x, dx, (0, 1), False), -1.)
