"""Check both sides of each schedule comparison and reject damaged traces."""
import json
import re
import unittest

from study import ARCHIVE, HERE, LEVELS, archive, compare_inputs, sha, summary, tables, trace
from replay import replay


class HeldGravity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = archive()
        cls.manifest = json.loads((ARCHIVE/"checks.json").read_bytes())

    def test_build_inputs(self):
        self.assertEqual(sha((ARCHIVE/"checks.json").read_bytes()), "6a431a3dfbe0917c9d5bdfd5c0e3c6d904ac72a0e2ceb31910751738cb6c50c0")
        m = self.manifest
        self.assertEqual(m["workspace"]["tests"], [1071, 0, 10])
        self.assertEqual(m["slurm"]["test"]["tests"], [1073, 0, 10])
        self.assertEqual(m["slurm"]["build"]["tests"], [6, 0, 0])
        self.assertEqual(len(m["workspace"]["logs"]), 3)
        for digest in m["workspace"]["logs"] + [m["workspace"]["receipt"]]:
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        for record in m["slurm"].values():
            for field in ("log", "script"):
                self.assertRegex(record[field], r"^[0-9a-f]{64}$")

    def test_case_matrix(self):
        self.assertEqual(len(self.data), 36)
        for (name, n), (states, m) in self.data.items():
            if name.startswith("prefix"):
                self.assertEqual(len(m["hydro"]), 128)
                self.assertEqual(sum(row[3] for row in m["hydro"]), 32*(9+27))
                self.assertEqual(sum(row[5] for row in m["hydro"]), m["mixed"])
                self.assertEqual(m["mixed"], 1920)
                self.assertEqual(len(states), 2*n+1)
            elif name.startswith("contact"):
                self.assertEqual(m["changed"], 40)
                self.assertEqual(m["deferred"], 12)
                self.assertEqual(len(states), 2*n+1)
            else:
                self.assertEqual([len(s.cells) for s in states[::n]], [64, 65, 64, 65, 64])
                self.assertNotEqual(m["remap"], 0.)
                self.assertEqual(len(states), 4*n+1)

    def test_report_and_registered_screen(self):
        lines = (HERE/"README.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual([s for s in lines if s.startswith("| ")], list(tables(self.data)))
        stats = summary(self.data)
        self.assertGreater(stats["density"], 0)
        self.assertGreater(stats["pressure"], 0)
        self.assertAlmostEqual(stats["mean_drift"], 2.649046906608952e-17, delta=1e-28)
        verdict = stats["screen"]
        self.assertEqual({k: v["passed"] for k, v in verdict.items()}, {"prefix": True, "contact": True})
        for entry in verdict.values():
            self.assertEqual(len(entry["gains"]), len(LEVELS))
            self.assertEqual(len(entry["ratios"]), 2)

    def test_incomplete_or_corrupted_stage(self):
        def damage(pattern, column, value, reason, resumed=False):
            lines = trace(self.manifest, "prefix-held-2").decode().splitlines()
            start = lines.index("RESUME")+1 if resumed else 0
            j = next(i for i in range(start, len(lines)) if re.match(pattern, lines[i]))
            row = lines[j].split()
            self.assertNotEqual(row[column], value)
            row[column] = value
            lines[j] = " ".join(row)
            with self.subTest(case=pattern), self.assertRaisesRegex(ValueError, reason):
                replay("\n".join(lines), "prefix-held", 2)
        damage("HYDRO 0 1 ", 3, "0", "fixed gas cadence")
        damage("HYDRO 0 2 ", 6, "27", "fixed gas cadence")
        damage("HYDRO 0 4 ", 4, "0", "fixed gas cadence")
        damage("HYDRO 0 3 ", 2, "2", "invalid HYDRO")
        damage("FORCE 0 1 ", 4, "1", "masked solves")
        damage("FORCE 0 4 ", -1, "0.001", "net force")
        damage("HYDRO ", 3, "0", "restart", resumed=True)

    def test_comparison_rejects_mismatched_cadence(self):
        damaged = dict(self.data)
        key = "prefix-held", 4
        states, metrics = damaged[key]
        rows = list(metrics["hydro"])
        # Timing and counts per trajectory can pass while face work differs.
        rows[1] = (*rows[1][:4], rows[1][4] + 1, rows[1][5])
        damaged[key] = (states, dict(metrics, hydro=rows))
        with self.assertRaisesRegex(ValueError, "different gas schedule"):
            compare_inputs(damaged)


if __name__ == "__main__":
    unittest.main()
