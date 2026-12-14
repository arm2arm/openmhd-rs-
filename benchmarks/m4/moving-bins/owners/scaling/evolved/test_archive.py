"""Fast checks of registered case coverage, native hashes and archive corruption."""
import copy
import lzma
import unittest

import archive


class ArchiveChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta, cls.reports = archive.catalogue(archive.ORIGINAL)
        cls.folder = archive.DATA/archive.ORIGINAL[:10]

    def test_larger_schedules_are_explicit(self):
        self.assertEqual(len(self.reports), 8)
        self.assertEqual(self.meta["runs"]["n32-w4-rest"]["status"], "failed")
        self.assertEqual(self.meta["runs"]["n32-w8-rest"], {"status": "withheld"})
        for n, grid in self.meta["grids"].items():
            archive.read(self.folder/f"n{n}.xz", grid["sha256"])

    def test_corrected_grid_coverage_and_provenance(self):
        meta, reports = archive.catalogue(archive.REVISED)
        self.assertNotEqual(meta["binary"], self.meta["binary"])
        self.assertEqual(len(reports), 10)
        self.assertEqual(len(meta["loader_stops"]), 2)
        for n, grid in meta["grids"].items():
            archive.read(archive.DATA/archive.REVISED[:10]/f"n{n}.xz", grid["sha256"])
        for w in (4, 8):
            run = reports[f"n32-w{w}-rest"]["report"]
            self.assertEqual(run["counts"]["ticks"], 4*w)
            self.assertLessEqual(run["counts"]["gcl"], 1e-12)

    def test_swapping_releases_is_rejected(self):
        meta, _ = archive.catalogue(archive.REVISED)
        key = "n8-w4-rest"
        with self.assertRaisesRegex(ValueError, "case settings"):
            archive.check_report(meta, key, 8, 4, "rest", self.reports[key])

    def test_stop_cannot_be_upgraded(self):
        for case in ("n32-w4-rest", "n32-w8-rest"):
            meta = copy.deepcopy(self.meta)
            meta["runs"][case]["status"] = "finished"
            with self.subTest(case=case), self.assertRaises(ValueError):
                archive.check_stop(self.folder, meta)

    def test_wrong_grid_or_ticks(self):
        key = "n8-w4-rest"
        record = copy.deepcopy(self.reports[key])
        with self.assertRaisesRegex(ValueError, "case settings"):
            archive.check_report(self.meta, key, 16, 4, "rest", record)
        record["ticks"] = self.reports["n8-w8-rest"]["ticks"]
        with self.assertRaisesRegex(ValueError, "tick digest"):
            archive.check_report(self.meta, key, 8, 4, "rest", record)

    def test_unshuffle_preserves_native_bytes(self):
        grid = self.meta["grids"]["8"]
        stream = lzma.decompress(archive.read(self.folder/"n8.xz", grid["sha256"]))
        raw = archive.unpack(stream, 8, grid["order"])
        for key, data in raw.items():
            self.assertEqual(archive.sha(data), self.reports[key]["report"]["cells"])
        with self.assertRaisesRegex(ValueError, "cell byte count"):
            archive.unpack(stream[:-1], 8, grid["order"])

    def test_changed_measurement(self):
        key = "n16-w4-rest"
        record = copy.deepcopy(self.reports[key])
        record["report"]["states"][2]["measured"]["limited"]["rms"] = 0.
        with self.assertRaisesRegex(ValueError, "measurement"):
            archive.check_report(self.meta, key, 16, 4, "rest", record)


if __name__ == "__main__":
    unittest.main()
