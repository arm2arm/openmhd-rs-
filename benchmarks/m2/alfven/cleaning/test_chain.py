"""Cross-check clocks, replay continuity and sensitivity with real archived data."""
from copy import deepcopy
import gzip
import json
import unittest

from archive import DEFAULT
from chain import cases, compare, manifest, measure, series


class CleaningChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain = list(manifest(40))
        cls.frames = cls.chain[-1][2]
        cls.previous = json.loads((DEFAULT / "cases.json").read_bytes())
        cls.label = "standing-0"
        cls.svd = json.loads(gzip.decompress((DEFAULT / "current/standing-0.json.gz").read_bytes()))
        ordered = json.loads(gzip.decompress((DEFAULT / "ordered.json.gz").read_bytes()))
        cls.ordered = dict(record=deepcopy(cls.svd["record"]), fit="fixed-order-normal-equations",
                           intervals=ordered[cls.label]["intervals"])

    def test_archived_cleaning_chain_through_window_40(self):
        folder = DEFAULT.parent / "b01-cleaning-w40-20261215"
        result = measure(folder, 40)
        self.assertEqual(result, json.loads((folder / "verification.json").read_bytes()))
        self.assertEqual((result["intervals"], result["changed_intervals"]), (6166, 4480))
        self.assertEqual(result["cell_stage_checks_per_fit"], 2 * 512 * 6166)
        self.assertFalse(result["full_period"])

    def test_explicit_previous_archive(self):
        old = DEFAULT.parent/"b01-cleaning-w40-20261215"
        new = DEFAULT.parent/"next"
        paths, decisions = series(new, 44, [old])
        self.assertEqual(list(paths), list(range(37, 45)))
        self.assertEqual(paths[40], old/"40")
        self.assertEqual(paths[41], new/"41")
        self.assertEqual(set(decisions), {40})
        for end, previous in [(40, [old]), (44, [old, old])]:
            with self.assertRaises(ValueError):
                series(new, end, previous)

    def test_join_through_44(self):
        old = DEFAULT.parent/"b01-cleaning-w40-20261215"
        new = DEFAULT.parent/"b01-cleaning-w44-20261215"
        result = measure(new, 44, [old])
        self.assertEqual(result, json.loads((new/"verification.json").read_bytes()))
        self.assertEqual((result["intervals"], result["changed_intervals"]), (12328, 8738))
        self.assertEqual(result["cell_stage_checks_per_fit"], 12623872)
        self.assertFalse(result["full_period"])

    def test_registered_lineage(self):
        previous = self.previous
        for n, data, frames in self.chain:
            self.assertEqual(len(data), 6)
            for label, case in data.items():
                self.assertEqual(case["parent"], previous[label]["checkpoint"])
                self.assertEqual(case["native"], frames[label]["windows"][n-1]["native_sha256"])
                self.assertEqual(case["window"], n)
            previous = data
        self.assertEqual(len(self.chain), 4)

    def test_wrong_parent_frame_or_window(self):
        prior = deepcopy(self.previous)
        prior[self.label]["checkpoint"] = "0"*64
        swapped = dict(self.frames)
        swapped[self.label] = self.frames["standing-1"]
        for n, data, previous in ((37, self.frames, prior), (37, swapped, self.previous),
                                  (37, self.frames, {}), (36, self.frames, self.previous),
                                  (37., self.frames, self.previous), (129, self.frames, self.previous)):
            with self.assertRaises(ValueError):
                cases(data, n, previous)

    def test_two_methods_and_controls(self):
        case = self.previous[self.label]
        ticks = self.frames[self.label]["windows"][35]["intervals"]
        result = compare(case, self.label, [self.svd, self.ordered], ticks)
        self.assertEqual(result["svd"]["intervals"], 257)
        for fault in ("method", "ticks", "binary", "fingerprint", "comparison_native",
                      "comparison_checkpoint", "geometry", "control", "short", "insensitive"):
            with self.subTest(fault=fault):
                left, right, steps = deepcopy((self.svd, self.ordered, ticks))
                if fault == "method":
                    right.pop("fit")
                elif fault == "ticks":
                    steps[0][1] += 1
                elif fault == "geometry":
                    right["intervals"][0]["lost"] += 1
                elif fault == "control":
                    right["intervals"][0]["freeze_radius"] = 1e-8
                elif fault == "short":
                    right["intervals"].pop()
                elif fault == "insensitive":
                    for packet in (left, right):
                        for row in packet["intervals"]:
                            row["omit_damping"] = 0.
                else:
                    for packet in (left, right):
                        packet["record"]["hashes"][fault] = "2"*64
                with self.assertRaises(ValueError):
                    compare(case, self.label, [left, right], steps)


if __name__ == "__main__":
    unittest.main()
