"""Independent archive reader controls on REANA."""
import unittest

from census import flags, neighbors, overlap


class Census(unittest.TestCase):
    def test_graph(self):
        n = 4
        field = [(0., 0., 0.)]*(2*n**3)
        field[0] = (2., -2., 0.)
        marked = flags(n, field)
        self.assertEqual(list(marked), [1]+[0]*(len(field)-1))
        self.assertEqual(list(neighbors(n, 0)), [(1, 3), (4, 12), (16, 112)])
        self.assertEqual(overlap(n, marked, 11)["selected"], 6)
        with self.assertRaises(ValueError):
            flags(n, field[:-1])

    def test_overlap(self):
        n = 16
        all_faces = overlap(n, bytes([1])*(2*n**3), 11)
        self.assertEqual(all_faces, dict(selected=24576, geometric=6464, both=6464))
        no_faces = overlap(n, bytes(2*n**3), 12)
        self.assertEqual(no_faces, dict(selected=0, geometric=6496, both=0))
