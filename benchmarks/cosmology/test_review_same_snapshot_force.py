"""Controls for pairing native force rows to the same periodic particle state."""

import unittest

import numpy as np

from review_same_snapshot_force import force_columns, match_position


class SameSnapshotForceReviewTests(unittest.TestCase):
    def test_force_rows_require_exact_order_and_mass(self):
        header = b"id,mass,x,y,z,gx,gy,gz\n"
        first = b"3,1,1,2,3,-4,5,6\n"
        second = b"7,2,7,8,9,10,-11,12\n"
        ids = np.array([3, 7], dtype=np.uint64)
        masses = np.array([1., 2.])
        positions, force = force_columns(header + first + second, ids, masses)
        np.testing.assert_array_equal(positions, [[1., 2., 3.], [7., 8., 9.]])
        np.testing.assert_array_equal(force, [[-4., 5., 6.], [10., -11., 12.]])
        wrong_mass = second.replace(b"7,2,", b"7,3,", 1)
        for rows in (second + first, first + first, first + wrong_mass):
            with self.assertRaisesRegex(ValueError, "original IDs or mass"):
                force_columns(header + rows, ids, masses)

    def test_periodic_position_join_rejects_an_unshifted_particle(self):
        length = 8.
        initial = np.array([[7.75, .5, 6.], [.25, 7.5, 7.]])
        shifted = (initial + [1., -1., 2.]) % length
        self.assertEqual(match_position(shifted, shifted, length), 0.)
        almost_zero = np.array([[np.nextafter(length, 0.), 1., 2.]])
        self.assertLess(match_position(almost_zero, np.array([[0., 1., 2.]]), length), 2e-15)
        with self.assertRaisesRegex(ValueError, "registered translation"):
            match_position(initial, shifted, length)
        with self.assertRaisesRegex(ValueError, "inventory or bounds"):
            match_position(initial + [length, 0., 0.], shifted, length)
