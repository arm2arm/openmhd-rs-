"""Check the cadence labels, errors and independent reference replay before release."""
from copy import deepcopy
import json
import tarfile
import unittest

from cadence import GROUPS, PREVIOUS, SCHEDULES, SingleWindow, compare_group, measure, sha


class CadenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = PREVIOUS / "fluid-d8.tar.xz"
        manifest = json.loads((PREVIOUS / "checks.json").read_bytes())
        if sha(path.read_bytes()) != manifest["archives"]["fluid-d8"]:
            raise ValueError("unverified control")
        cls.group = "fluid-spectral-g8p16"
        with tarfile.open(path, "r:xz") as source:
            cls.trace = source.extractfile(cls.group + "-sub2-2/trace.txt").read()

    def test_schedules(self):
        for key in GROUPS:
            wave = SingleWindow(key)
            self.assertEqual((wave.n, wave.m, wave.p), (8, 16, 16 if "d16" in key else 8))
            self.assertEqual((wave.dt, wave.windows), (1 / 512, 1))
            self.assertEqual(wave.post_count(), 512 * (6 if key.startswith("fluid") else 5))
            self.assertEqual(wave.face_posts(0, 8), 2 if key.startswith("fluid") else 1)
        with self.assertRaises(ValueError):
            SingleWindow("fluid-spectral-g8p8")

    def test_original_control(self):
        self.assertEqual(measure(self.group, "C", self.trace)["windows"], 8)

    def test_two_windows_cannot_claim_one(self):
        altered = self.trace.replace(b"g8p16-sub2", b"g8p16-sub1", 1)
        with self.assertRaises(ValueError):
            measure(self.group, "B", altered)

    def test_missing_restart(self):
        with self.assertRaises(ValueError):
            measure(self.group, "C", self.trace.replace(b"RESUME", b"REPLACED"))

    def test_paired_contrasts(self):
        rows = {name: dict(level=level, case=f"{self.group}-sub{count}", schedule=name,
                           windows=2 * level * count, opening="same", totals=dict(gd=i, total=-i))
                for i, (name, (level, count)) in enumerate(SCHEDULES.items())}
        result = compare_group(rows)
        self.assertEqual(result["gd"]["gravity"], 1)
        self.assertEqual(result["total"]["gas_and_motion"], -1)
        for key, value in (("schedule", "A"), ("level", 1), ("opening", "changed"),
                           ("case", self.group + "d16-sub1"), ("windows", 8)):
            bad = deepcopy(rows)
            bad["B"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare_group(bad)


if __name__ == "__main__":
    unittest.main()
