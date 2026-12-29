"""Selection controls, including periodic wrapping and deterministic ties."""
import unittest
import numpy as np

from close_force import PARTS, SOURCE, groups, indices


class Selection(unittest.TestCase):
    def test_strict_seam_and_ties(self):
        # The first pair spans the seam. The middle pair is exactly on the cut.
        x = np.zeros((6, 3))
        x[:, 0] = [1/32, 31/32, 1/4, 3/8, 5/8, 3/4]
        result = groups(x, 1., 1/8, 1, 2)
        self.assertEqual(result["close"], [[1, 1/16, 1/16, 1], [2, 1/16, 1/16, 1]])
        self.assertEqual(result["dense"], [[3, 1/8, 1/8, 0], [4, 1/8, 1/8, 0]])

    def test_dense_rank_and_multiple_contacts(self):
        x = np.zeros((7, 3))
        x[:, 0] = [0, 1/64, 2/64, 1/4, 1/2, 5/8, 3/4]
        result = groups(x, 1., 3/64, 2, 1)
        self.assertEqual([row[-1] for row in result["close"]], [2, 2, 2])
        self.assertEqual(result["dense"], [[6, 1/8, 1/8, 0]])
        with self.assertRaises(ValueError):
            groups(x, 1., 3/64, 2, 5)
        x[0] = x[1]
        with self.assertRaises(ValueError):
            groups(x, 1., 3/64, 2, 1)

    def test_split_inventory(self):
        data = dict(source=SOURCE, close=[[i] for i in range(1, 24, 2)], dense=[[2], [4]])
        parts = [indices(data, name).tolist() for name in PARTS]
        self.assertEqual([len(x) for x in parts], [3, 3, 2, 2, 2, 2])
        self.assertEqual(sum(parts[:-1], []), list(range(0, 23, 2)))
        self.assertEqual(parts[-1], [1, 3])
        data["close"][1] = [1]
        with self.assertRaises(ValueError):
            indices(data, "close-0")


if __name__ == "__main__":
    unittest.main()
