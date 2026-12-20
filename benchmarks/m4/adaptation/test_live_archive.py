"""Replay the small changed-rank gravity campaign without an MPI installation."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import verify_density
from verify_live import inspect

ARCHIVE = Path(__file__).resolve().parents[3] / "tests/reference/m4_adaptation/7d8a28da67/live-traces.zip"
DIGEST = "ce48f1088ff1a45c99a693a411ac92ecaff66657a70a422213aa186ffb9106c2"


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
            raise ValueError("changed trajectory archive")
        with ZipFile(ARCHIVE) as archive, TemporaryDirectory() as output:
            archive.extractall(output)
            cls.report = inspect(Path(output))
            cls.expected = json.loads(archive.read("review.json"))

    def test_all_jobs_and_matches(self):
        self.assertEqual(self.report, self.expected)
        self.assertEqual(set(map(int, self.report["jobs"])), set(range(6318, 6344)) - {6327, 6328, 6329})
        for case in self.report["trajectories"].values():
            checkpoints = case["checkpoints"]
            for name in ("duo", "direct", "restart"):
                self.assertEqual(checkpoints[name], checkpoints["serial"])
            expected = {"prefix": (160, 80), "duo": (364, 212),
                        "direct": (868, 516), "restart": (492, 312)}
            for name, counts in expected.items():
                windows = case["segments"][name]["windows"]
                self.assertEqual(tuple(sum(w[k] for w in windows)
                                       for k in ("sent", "sent_pending")), counts)

    def test_energy_repair_is_limited_to_edits(self):
        for law, data in self.report["trajectories"].items():
            for run in data["histories"].values():
                self.assertEqual(run["counts"], {"Split": 11, "Merge": 3, "Keep": 2})
                self.assertEqual(run["exceedances"], dict.fromkeys(verify_density.DIV, 48))
                self.assertGreater(abs(run["sum_evolution"]), 4e-8)
                if law == "live":
                    self.assertLess(abs(run["sum_edit"]), 1e-12)
                else:
                    self.assertGreater(run["sum_edit"], .0026)

    def test_force_sensitivity_remains(self):
        for key in ("gas_rms", "dm_rms"):
            x, y, z = (self.report["grids"][i][key] for i in ("4", "8", "16"))
            self.assertTrue(0 < x < y < z)


if __name__ == "__main__":
    unittest.main()
