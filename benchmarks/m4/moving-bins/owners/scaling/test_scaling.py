"""Exercise the scaling acceptance rules on stored and deliberately altered ranks."""
from copy import deepcopy
import json
import unittest

from replay_scaling import DEFAULT, LAYOUTS, checked, layout, load_runs, sha, validate, verify


class ScalingChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = load_runs(DEFAULT)
        cls.runs = {layout(r): r for r in cls.jobs}
        cls.seal = json.loads((DEFAULT / "checks.json").read_bytes())

    def test_scientific_replay(self):
        results = checked(DEFAULT)
        self.assertEqual(len(results), 14)
        self.assertEqual(sum(len(x["runs"]) for x in self.jobs), 38)
        for side in LAYOUTS:
            serial = results[f"{side}-1x1"]
            self.assertEqual(len(serial["divergence"]), 4)
            for ranks, workers in LAYOUTS[side]:
                point = results[f"{side}-{ranks}x{workers}"]
                self.assertEqual(point["checkpoint"], serial["checkpoint"])
                lo, hi = point["advance_range_ns"]
                times = point["median_ns"]
                self.assertLessEqual(lo, times["advance"])
                self.assertLessEqual(times["advance"], hi)
                self.assertGreater(min(times.values()), 0)
                self.assertLess(times["exchange"], times["advance"])
                self.assertEqual(sum(c[-1] > 0 for c in point["cuts"]), 1)

    def test_previous_native_states(self):
        images = DEFAULT/"images.json"
        self.assertEqual(sha(images), self.seal["images"]["sha256"])
        data = json.loads(images.read_bytes())
        self.assertEqual(len(data), 4)
        for side, build, previous in ((8, "22959bc2a3", "2292"), (16, "d7c327fa87", "2260")):
            old = json.loads((DEFAULT.parent/build/"images.json").read_bytes())[previous]
            self.assertEqual(old, data[previous])
            row = self.seal["results"][f"{side}-1x1"]
            new = data[str(row["job"])]
            self.assertNotEqual(old["source_id"], new["source_id"])
            self.assertEqual(new["serial"]["file"], row["checkpoint"])
            for field in ("sha256", "compared_bytes"):
                self.assertEqual(old["serial"][field], new["serial"][field])

    def test_missing_layout_or_trial(self):
        with self.assertRaisesRegex(ValueError, "missing Slurm run"):
            verify(self.jobs[:-1])
        run = deepcopy(self.runs[8, 2, 1])
        del run["runs"]["trial1"]
        with self.assertRaisesRegex(ValueError, "extra trial"):
            validate(run, self.runs[8, 1, 1])

    def test_wrong_resolution(self):
        with self.assertRaisesRegex(ValueError, "wrong serial run"):
            validate(self.runs[8, 4, 1], self.runs[16, 1, 1])

    def damage(self, edit, message):
        run = deepcopy(self.runs[8, 2, 2])
        edit(run["runs"]["trial2"]["reports"][1])
        with self.assertRaisesRegex(ValueError, message):
            validate(run, self.runs[8, 1, 1])

    def test_divergence_at_intermediate_state(self):
        for k, value in ((-1, "0"*64), (6, "0.0"), (8, "NaN")):
            def edit(record):
                fields = record["DIVB"][1].split()
                fields[k] = value
                record["DIVB"][1] = " ".join(fields)
            with self.subTest(field=k):
                self.damage(edit, "divergence")

    def test_lost_sync(self):
        self.damage(lambda row: row["DIVB"].pop(), "missing synchronized state")

    def test_changed_budget_or_tick_digest(self):
        for k, value in ((17, "1e-2"), (-1, "0"*64)):
            def edit(row):
                lines = row["trace"].splitlines()
                fields = lines[10].split()
                fields[k] = value
                lines[10] = " ".join(fields)
                row["trace"] = "\n".join(lines)
            with self.subTest(field=k):
                self.damage(edit, "serial divergence")

    def test_duplicate_cpu(self):
        self.damage(lambda row: row.update(cpus=[1, 1]), "overlapping CPUs")

    def test_timing_violation(self):
        for k in (4, 5, 6):
            def edit(row):
                items = row["SCALE"][2].split()
                items[k] = "9999.000000000" if k == 6 else "9999000000000"
                row["SCALE"][2] = " ".join(items)
            with self.subTest(timer=k):
                self.damage(edit, "time|coverage")

    def test_extra_writer(self):
        self.damage(lambda row: row.update(FILE=["FILE 1 0 42"]), "endpoint writer")


if __name__ == "__main__":
    unittest.main()
