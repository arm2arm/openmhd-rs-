"""Negative controls and a complete replay of the archived moving-mesh fits."""
from copy import deepcopy
import json
import unittest

from replay_fits import DEFAULT, checked, evidence, fit_counts, metrics, read, receipt, verify


class FitChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info = json.loads((DEFAULT/"checks.json").read_bytes())
        cls.jobs = [read(DEFAULT/name) for name in cls.info["hashes"]]
        cls.cases = {job["case"]: job for job in cls.jobs}

    def test_scientific_replay(self):
        results = checked(DEFAULT)
        self.assertEqual(len(results), 11)
        self.assertEqual(sum(len(j["runs"]) for j in self.jobs), 33)
        for key in ("small", "r2", "r4", "r8", "r16", "irregular"):
            first, second = (results[key][mode] for mode in ("window", "fits"))
            self.assertEqual(first["payload"], second["payload"])
            self.assertEqual(first["cuts"], second["cuts"])
            self.assertLessEqual(second["fits"], first["fits"])
            self.assertEqual(first["trials"], 3 if key.startswith("r") else 1)
        self.assertLess(results["r16"]["fits"]["fits"], results["r16"]["window"]["fits"])

    def test_missing_allocations_and_repeated_trials(self):
        with self.assertRaisesRegex(ValueError, "missing fit"):
            verify(self.jobs[:-1])
        run = deepcopy(self.cases["r4"])
        run["runs"]["copy"] = run["runs"].pop("fits1")
        with self.assertRaisesRegex(ValueError, "missing or reordered"):
            receipt(run)

    def test_changed_fault_evidence_or_gate(self):
        controls = deepcopy(self.info["controls"])
        controls["relay"].pop()
        with self.assertRaisesRegex(ValueError, "fault proof"):
            evidence(self.info["schedule"], controls)
        lines = [line.split()[0]+" small" if " small " in line else line for line in self.info["schedule"]]
        with self.assertRaisesRegex(ValueError, "dependency"):
            evidence(lines, self.info["controls"])

    def test_fit_coverage_and_synchronized_fallback(self):
        for i, size in ((0, 0), (3, 511)):
            part = deepcopy(self.cases["small"]["runs"]["fits"])
            lines = part["reports"][0]["FITS"]
            lines[i] = lines[i].rsplit(" ", 1)[0]+f" {size}"
            with self.assertRaisesRegex(ValueError, "fit coverage|fit count"):
                fit_counts(part, "fits", 512)

    def test_missing_transpose_entry(self):
        part = deepcopy(self.cases["small"]["runs"]["fits"])
        lines = part["reports"][0]["matrix"]
        words = lines[0].split()
        words[5] = str(int(words[5])-1)
        lines[0] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "transpose mismatch"):
            fit_counts(part, "fits", 512)

    def test_different_placement(self):
        run = deepcopy(self.cases["small"])
        members = run["runs"]["fits"]["reports"]
        members[1]["node"] = members[0]["node"]
        members[1]["cpus"] = members[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            receipt(run)

    def test_different_work_and_divergence(self):
        for key in ("field", "DIVB"):
            run = deepcopy(self.cases["small"])
            run["runs"]["fits"]["reports"][0][key].pop()
            with self.assertRaisesRegex(ValueError, "changed field|synchronized state"):
                metrics(run, self.cases["s8"])

    def test_corrupt_restart(self):
        run = deepcopy(self.cases["restart"])
        run["prefix"] = run["serial"]
        with self.assertRaisesRegex(ValueError, "restart source"):
            verify([run if x["case"] == "restart" else x for x in self.jobs])
        run["runs"]["restart"]["checkpoint"] = "0"*64
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            metrics(run, self.cases["gas"])


if __name__ == "__main__":
    unittest.main()
