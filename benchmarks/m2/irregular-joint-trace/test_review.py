"""Independent controls for native record checks and retrospective identities."""

import unittest

import numpy as np

from review import decode, lower_bound, quadratic


class Review(unittest.TestCase):
    def test_bad_record(self):
        with self.assertRaisesRegex(ValueError, "hash or header"):
            decode(b"bad", "0"*64, 8)

    def test_fine_line(self):
        v = np.array([0.75, 0.25])
        a = np.array([1., -2.])
        b = np.array([0., -2.])
        row = quadratic(v, a, b)
        self.assertEqual(lower_bound(row), 1.)
        self.assertEqual(sum(row), 1.)
        self.assertIsNone(lower_bound(-row))
        self.assertEqual(lower_bound(row-row), 0.)


if __name__ == "__main__":
    unittest.main()
