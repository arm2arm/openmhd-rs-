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

    def test_two_real_positive_x_crossings_through_48(self):
        from origin import audit, checkpoint
        from origin_archive import read_series, review

        prior = [DEFAULT.parent/f"b01-cleaning-w{n}-20261215" for n in (40, 44)]
        scalar = DEFAULT.parent/"b01-cleaning-w48-20261215"
        origins = DEFAULT.parent/"b01-origins-w48-20261215"
        result = review(origins, scalar, 44, 48, prior)
        self.assertEqual(result, json.loads((origins/"verification.json").read_bytes()))
        self.assertEqual((result["intervals"], result["endpoints"]), (6164, 24))
        self.assertFalse(result["full_period"])
        self.assertEqual(result["accumulated_turn_changes"], 2)
        changes = [(k, r["window"]) for k, frame in result["frames"].items() for r in frame if r["crossings"]]
        self.assertCountEqual(changes, [("standing-2", 47), ("travelling-2", 48)])
        for label, n in changes:
            bodies, records = read_series(origins, label, 4, {})
            i = n-45
            item = records[i]
            a = checkpoint(bodies[i], label, n-1, item["case"]["parent"])
            b = checkpoint(bodies[i+1], label, n, item["case"]["checkpoint"])
            self.assertGreater(a[1][0], 0.98)
            self.assertLess(b[1][0], 0.01)
            self.assertEqual((a[1][3:], b[1][3:]), ((0, 0, -1), (1, 0, -1)))
            # The position alone is periodic. Omitting the turn must fail.
            broken = b[0], b[1][:3]+a[1][3:]
            ticks = [row[:2] for row in item["rows"]]
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "signed winding"):
                audit(a, broken, item["rows"], item["clock"], ticks)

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

    def test_fit_lengths_must_match_each_other_and_clock(self):
        ticks = self.frames[self.label]["windows"][35]["intervals"]
        for index in (0, 1):
            for change in ("shorter", "longer"):
                packets = deepcopy([self.svd, self.ordered])
                rows = packets[index]["intervals"]
                if change == "shorter":
                    rows.pop()
                else:
                    rows.append(rows[-1])
                with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                    compare(self.previous[self.label], self.label, packets, ticks)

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
