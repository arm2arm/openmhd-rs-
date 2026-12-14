"""Sensitivity checks on the archived wave data, after decompression."""
from copy import deepcopy
import unittest

from check_b01_gauge import PACKET, check, check_quarter, load, replay
import json


class GaugeArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames, cls.record = load()

    def test_all_checkpoints(self):
        self.assertEqual(check(self.frames, self.record), 192)

    def test_quarter_links_to_original_capture_and_both_boosts(self):
        original = [json.loads((PACKET / f"standing-{i}.quarter.json").read_bytes()) for i in range(3)]
        for fault in ("rerun", "job", "parent", "second boost"):
            with self.subTest(fault=fault):
                reports = deepcopy(original)
                for report in reports:
                    if fault == "rerun":
                        report["recovery"]["native_rerun"] = True
                    elif fault == "job":
                        report["recovery"]["review_job"] = "1483"
                    elif fault == "parent":
                        report["comparisons"][0]["parent_sha256"].reverse()
                    else:
                        report["comparisons"][1]["passed"] = False
                with self.assertRaises(ValueError):
                    check_quarter(reports, self.frames, self.record)

    def test_reject_partial_or_invalid_series(self):
        label = "standing-1"
        for field in ("missing", "duration", "interval", "entry", "offset", "drift", "invalid", "build"):
            with self.subTest(field=field):
                entry = deepcopy(self.frames[label])
                row = entry["windows"][0]
                if field == "missing":
                    entry["windows"].pop()
                elif field == "duration":
                    row["clock"]["duration"] *= 2
                elif field == "interval":
                    row["intervals"][1][0] += 1
                elif field == "entry":
                    row["entering_offset"][0] = -0.
                elif field == "offset":
                    row["accepted_offset"][0] += 1e-14
                elif field == "drift":
                    row["intervals"][0][3][0] += 1e-6
                elif field == "invalid":
                    row["intervals"][0][2][0] = float("nan")
                else:
                    entry["reference_velocity"][1] = 0.
                with self.assertRaises(ValueError):
                    replay(label, entry)

    def test_reject_overclaim_and_duplicate_coverage(self):
        with self.assertRaises(ValueError):
            check(self.frames, dict(self.record, full_period=True))
        frames = dict(self.frames)
        damaged = frames["standing-0"] = deepcopy(frames["standing-0"])
        damaged["windows"][3]["job"] = damaged["windows"][1]["job"]
        with self.assertRaisesRegex(ValueError, "duplicate native record"):
            check(frames, self.record)


if __name__ == "__main__":
    unittest.main()
