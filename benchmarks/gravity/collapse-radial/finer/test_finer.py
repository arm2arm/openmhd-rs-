"""Checks on the sampling and case matrix of the radial grid doubling."""
import unittest

from finer import locations, names


class Finer(unittest.TestCase):
    def test_only_one_softening(self):
        for end in (20, 125):
            rows = list(names(end).values())
            self.assertEqual(len(rows), 5)
            self.assertEqual(rows[0], (512, "0.025", 1, 2, 6, end))
            self.assertTrue(all(x[:2] == (1024, "0.025") and x[-1] == end for x in rows[1:]))
            self.assertEqual({x[2:5] for x in rows[1:]}, {(1, 2, 6), (1, 2, 7), (1, 3, 6), (2, 2, 6)})

    def test_resolution_and_missing_peaks(self):
        def series(radii):
            return dict(dr=1/1024, frames={k: {"radius": r} for k, r in zip(("75", "80", "85"), radii)})
        result = locations(series([.125, .25, None]), series([.125, .25-1/1024, .5]))
        self.assertEqual(result["75"]["signed_change"], 0.)
        self.assertEqual(result["75"]["face_fraction"], 1/128)
        self.assertEqual(result["80"]["signed_change"], -1/1024)
        self.assertEqual(result["80"]["face_fraction"], 1/255)
        self.assertIsNone(result["85"]["signed_change"])


if __name__ == "__main__":
    unittest.main()
