"""Sensitivity checks on the archived wave data, after decompression."""
from copy import deepcopy
import unittest

from fractions import Fraction
from check_b01_gauge import GUIDE, PACKET, PERIOD, PERIOD_WINDOWS, TICKS, WIDTH, check, check_quarter, load, replay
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

    def test_terminal_clock_and_nonzero_gauge(self):
        # Extend a real boosted prefix with synthetic exact-mean stages.
        # This checks the reader's clock and carries no physical verdict.
        label = "travelling-1"
        frame = deepcopy(self.frames[label])
        rows = frame["windows"]
        rate = frame["rounded_rate"]
        v = list(map(Fraction, frame["reference_velocity"]))
        g = list(map(Fraction, GUIDE))
        exact = [v[j]*g[k] - v[k]*g[j] for j, k in ((1, 2), (2, 0), (0, 1))]
        elapsed = sum(Fraction(WIDTH*(b-a)/TICKS) for row in rows
                      for a, b, _, _ in row["intervals"])
        steps = [[i, i+4096, GUIDE, GUIDE] for i in range(0, TICKS, 4096)]
        for index in range(len(rows)+1, PERIOD_WINDOWS+1):
            start = rows[-1]["end"]
            before = after = rows[-1]["accepted_offset"]
            duration = PERIOD - start if index == PERIOD_WINDOWS else WIDTH
            dt = duration / len(steps)
            for _ in steps:
                after = [q + r*dt for q, r in zip(after, rate)]
            elapsed += len(steps)*Fraction(dt)
            error = max(abs(Fraction(q)-elapsed*r) for q, r in zip(after, exact))
            rows.append(dict(window=index, end=start+duration, accepted_steps=len(steps),
                             clock=dict(start=start, duration=duration, ticks=TICKS),
                             entering_offset=before, accepted_offset=after, intervals=steps,
                             max_stage_normalized_mean_drift=0., absolute_offset_roundoff=float(error)))
            frame["comparisons"].append(dict(window=index, end=start+duration))
        self.assertLess(duration, WIDTH)
        frame["full_period"] = True
        self.assertEqual(replay(label, frame, through=PERIOD_WINDOWS)["end"], PERIOD)
        for through in (127, 129, 128., True):
            with self.assertRaises(ValueError):
                replay(label, frame, through=through)
        with self.assertRaises(ValueError):
            replay(label, dict(frame, full_period=False), through=128)
        for key, bad in (("end", start+WIDTH), ("clock", dict(rows[-1]["clock"], duration=WIDTH)),
                         ("accepted_offset", before), ("intervals", steps[:-1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay(label, dict(frame, windows=rows[:-1]+[dict(rows[-1], **{key: bad})]), through=128)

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
