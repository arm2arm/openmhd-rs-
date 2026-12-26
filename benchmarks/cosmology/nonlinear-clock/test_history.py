"""Small labelled partitions for the matched-snapshot overlap diagnostic."""
import unittest

from history import overlap_metrics


def groups(*pairs):
    return [dict(leader=leader, particles=size) for leader, size in pairs]


class HaloHistory(unittest.TestCase):
    def test_identity_and_empty(self):
        for a, intersections, common in [
            (groups(), [], 0),
            (groups((3, 5), (1, 2)), [[1, 1, 2], [3, 3, 5]], 11),
        ]:
            row = overlap_metrics(a, a[::-1], intersections, 10)
            self.assertEqual(row["common_pairs"], common)
            for key in ("added_pairs", "lost_pairs", "entered", "left"):
                self.assertEqual(row[key], 0)

    def test_split_and_merger(self):
        separate = groups((1, 3), (4, 2))
        joined = groups((1, 5))
        split = overlap_metrics(separate, joined, [[1, 1, 3], [4, 1, 2]], 5)
        merge = overlap_metrics(joined, separate, [[1, 1, 3], [1, 4, 2]], 5)
        for row, lost, added in [(split, 6, 0), (merge, 0, 6)]:
            self.assertEqual(row["common_particles"], 5)
            self.assertEqual(row["common_pairs"], 4)
            self.assertEqual(row["lost_pairs"], lost)
            self.assertEqual(row["added_pairs"], added)

    def test_exchanged_members(self):
        # Candidate {1,2,3,4}, reference {2,3,5}. One common unordered pair.
        row = overlap_metrics(groups((1, 4)), groups((2, 3)), [[1, 2, 2]], 5)
        self.assertEqual((row["entered"], row["left"]), (2, 1))
        self.assertEqual((row["added_pairs"], row["lost_pairs"]), (5, 2))

    def test_reject_inconsistent_intersections(self):
        a = groups((1, 3), (4, 3))
        b = groups((1, 5), (6, 1))
        for cells in [
            [[1, 1, 1], [1, 1, 1]], [[1, 1, 4]], [[1, 1, 3], [4, 1, 3]],
            [[1, 1, 2], [4, 6, 2]], [[4, 1, 3]], [[1, 1, 2], [4, 5, 1]],
            [[1, 1, True]], [[1, 1, 0]], [[1, 1, -1]], [[1, 1, 1.0]],
        ]:
            with self.subTest(cells=cells), self.assertRaises(ValueError):
                overlap_metrics(a, b, cells, 12)
        with self.assertRaises(ValueError):
            overlap_metrics(a, b, [[1, 1, 1]], 10)
        with self.assertRaises(ValueError):
            overlap_metrics(a + a, b, [], 12)


if __name__ == "__main__":
    unittest.main()
