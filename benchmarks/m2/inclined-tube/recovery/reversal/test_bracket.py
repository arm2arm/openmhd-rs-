"""Signed budgets and rejection controls for intermediate checkpoints."""
import io
import unittest

from bracket import band, close
from frames import BANDS, radii, read
from records import check_snapshot, partition, prefix, windows


class Bracket(unittest.TestCase):
    def test_alignment(self):
        self.assertEqual(list(windows(16, 11)), [11])
        self.assertEqual(list(windows(32, 11)), [22, 23])
        with self.assertRaisesRegex(ValueError, "window"):
            windows(32, 13)

    def test_signed(self):
        values = band([.25, .75, .125, .375, .5])
        self.assertEqual(values["projection"], -.625)
        close(.25, .5, values)
        values["face"] *= -1
        with self.assertRaisesRegex(ValueError, "closure"):
            close(.25, .5, values)

    def test_regions(self):
        cells = radii(16, 11)
        self.assertEqual(sorted(i for ids in cells for i in ids), list(range(8192)))
        counts = list(map(len, cells))
        block = [["local", str(i), str(n), *([".25"]*5)] for i, n in enumerate(counts)]
        partition(block, BANDS, counts, [.25]*4, [1.]*5, 1.)
        block[-1][-1] = "0"
        with self.assertRaisesRegex(ValueError, "region closure"):
            partition(block, BANDS, counts, [.25]*4, [1.]*5, 1.)

    def test_checkpoint(self):
        fields = {"drift": {"digest": "a"}, "local": {"digest": "b"}}
        sample = dict(step=22, sha256="x", fields=fields, conservation=0.)
        check_snapshot(22, sample, ["22", "x", "a", "b"])
        with self.assertRaisesRegex(ValueError, "changed checkpoint"):
            check_snapshot(22, sample, ["22", "x", "b", "a"])
        with self.assertRaisesRegex(ValueError, "length or clock"):
            read(io.BytesIO(b"PAIRED_TUBE_1 16\n"), 16)

    def test_prefix(self):
        self.assertEqual(prefix(b"a\nb\n", 1), prefix(b"a\nc\n", 1))
        with self.assertRaisesRegex(ValueError, "short prefix"):
            prefix(b"a\nb", 2)
