"""An incremental archive must prove every original window in chronological order."""

from pathlib import Path
import tempfile
import unittest

from prefix import scalar_folders


class Sequence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.old = Path(folder.name)/"old"
        self.new = Path(folder.name)/"new"
        for root, n in [(self.old, 10), (self.new, 11), (self.new, 12)]:
            (root/str(n)).mkdir(parents=True)

    def test_exact_coverage(self):
        self.assertEqual(scalar_folders([self.old, self.new], 12),
                         {10: self.old/"10", 11: self.new/"11", 12: self.new/"12"})

    def test_reordered_or_missing_segment(self):
        for sources in ([self.new, self.old], [self.old], [self.new], [self.old, self.old, self.new]):
            with self.subTest(sources=sources), self.assertRaises(ValueError):
                scalar_folders(sources, 12)

    def test_overlap(self):
        (self.new/"10").mkdir()
        with self.assertRaises(ValueError):
            scalar_folders([self.old, self.new], 12)

    def test_gap(self):
        (self.new/"14").mkdir()
        with self.assertRaises(ValueError):
            scalar_folders([self.old, self.new], 14)


if __name__ == "__main__":
    unittest.main()
