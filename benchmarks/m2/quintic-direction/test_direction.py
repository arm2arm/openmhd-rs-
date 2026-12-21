"""Small controls for the registered sign and triangle test."""
from fractions import Fraction
import gzip
import struct
from pathlib import Path
import tempfile
import unittest

import numpy as np

from archived import replay
from audit_direction import members
from direction import VERTICES, alignment, bound, gram, minimum, signs
from freeze import estimate


class Control(unittest.TestCase):
    def test_proxy_is_cubic_minus_quintic(self):
        field = np.array([[1., 2., .4]])
        higher = np.array([[2., 4., .4]])
        self.assertEqual(estimate(field, higher), np.array([[-1., -2., 0.]], dtype="<f8").tobytes())
        higher[0, 2] += 1.e-14
        with self.assertRaises(ValueError):
            estimate(field, higher)

    def test_zero_and_crossing(self):
        e = np.array([[0., 0., 0.], [1., 0., 0.]])
        d = np.array([[3., 4., 0.], [-3., 0., 0.]])
        result = signs(np.array([.25, .75]), e, -e, d, np.zeros(2))
        self.assertEqual(result["slope"]["observed"], -1.)
        self.assertEqual(result["finite"]["observed"], 2.)
        self.assertEqual(result["slope"]["uncertainty"], 0.)
        self.assertFalse(result["slope"]["same_sign"])
        self.assertTrue(result["finite"]["same_sign"])

    def test_unresolved_derivative(self):
        x = np.empty((1, 3))
        x.fill(0.)
        result = signs(np.ones(1), x, x, x+1., np.array([1.e-30]))
        self.assertFalse(result["slope"]["resolved"])
        self.assertTrue(result["finite"]["resolved"])

    def test_regions(self):
        x = np.array([[.5, .5, .5], [.7, .5, .5], [.25, .5, .5], [.85, .5, .5]])
        field = np.eye(4, 3)
        rows = alignment(x, np.full(4, .25), field, -field, field)
        self.assertEqual([r["cells"] for r in rows.values()], [4, 2, 1, 1])
        self.assertEqual(rows["cutoff"]["quintic"], -1.)
        self.assertIsNone(rows["exterior"]["withheld"])

    def test_archive_rejection(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"changed.tar.gz"
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "archive identity"):
                members(path, "0"*64, "screen-native.bin")

    def test_altered_interior_field(self):
        tags = (b"periodic-external-field-divergence-v1", b"external", b"delivered-b-v1")
        header = b"".join(struct.pack("<Q", len(tag))+tag for tag in tags)
        raw = header+struct.pack("<Q6d", 1, 0., 0., .4, 0., 0., 0.)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"interior.bin.gz"
            path.write_bytes(gzip.compress(raw))
            with self.assertRaisesRegex(ValueError, "archived field bytes"):
                replay({}, None, 1, np.array([[0., 1.e-14, .4]]), None, path)

    def test_hull_edge_vertex_and_interior(self):
        self.assertEqual(minimum([[1, 0, 2], [0, 1, 2], [2, 2, 5]]), Fraction(1, 2))
        self.assertEqual(minimum([[-1, 0, 0], [0, 1, 0], [0, 0, 1]]), -1)
        self.assertEqual(minimum([[1, 0, 0], [0, 2, 0], [0, 0, 3]]), Fraction(6, 11))

    def test_flat_line(self):
        self.assertEqual(minimum([[1, 0, 0], [0, 1, 1], [0, 1, 1]]), Fraction(1, 2))
        self.assertEqual(minimum([[2]*3 for _ in range(3)]), 2)
        with self.assertRaises(ValueError):
            minimum([[1, 2], [1, 2]])

    def test_only_target_free_and_linear(self):
        q = np.array([[1., 2., 3.], [-1., 2., 3.]])
        v = np.array([1., 2.])
        data = dict.fromkeys(VERTICES, q)
        first = gram(v, data, "cell_ls")
        other = gram(v, data, "face_mean")
        self.assertEqual(first, [["1"]*3 for _ in range(3)])
        self.assertEqual(bound(first, other, 1.e-12)["minimum_exact"], "3")
        self.assertTrue(bound(first, first, 1.e-12)["excludes_decrease"])
        self.assertFalse(bound(other, first, 1.e-12)["excludes_decrease"])
        with self.assertRaises(ValueError):
            gram(v, data, "face_limited")
        with self.assertRaises(ValueError):
            gram(v, dict(data, axial_with_reference=q), "cell_ls")


if __name__ == "__main__":
    unittest.main()
