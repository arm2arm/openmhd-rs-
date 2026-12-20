"""Configuration, accounting, independent geometry and corruption checks."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from live_initial import cell, initial
from run_live import configuration, driver_mode, submit
from verify_density import history
from verify_live import THREADS, fit_records
from test_density import sample


class Tests(unittest.TestCase):
    def test_quadrature_recovers_regular_cube_and_nonlinear_control(self):
        sites = [(i/4, j/4, k/4) for i in range(4) for j in range(4) for k in range(4)]
        volume, center = cell(sites[0], sites)
        self.assertAlmostEqual(volume, 1/64, places=14)
        for x in center:
            self.assertAlmostEqual(x, 0., places=14)
        self.assertAlmostEqual(initial()[0], 1.0000351903228737, places=12)
        self.assertAlmostEqual(initial()[4], 1.547013813469445, places=12)

    def test_pilot_cannot_qualify_the_long_run(self):
        data = sample()[0].split()
        data[2:6] = ["Merge", data[3], data[3], "63"]
        data[6] = ".005"
        row = " ".join(data)
        history([row], pilot=True)
        with self.assertRaisesRegex(ValueError, "repeated edit"):
            history([row])

    def test_fit_diagnostics_reject_omitted_or_stale_fits(self):
        lines = ["FIT 0 8 34 8e-13 2e-15 .03 .02", "FIT 1 8 0 0 1e-14 .02 .01"]
        blocks = [dict(action="Merge", edit_energy=1e-14), dict(action="Keep", edit_energy=0.)]
        self.assertEqual(len(fit_records(lines, 8, blocks)), 2)
        with self.assertRaises(ValueError):
            fit_records(lines[:1], 8, blocks)
        for row, col, value in [(0, 0, "X"), (1, 1, "0"), (0, 2, "16"), (1, 3, "1"),
                                (0, 3, "0"), (0, 4, "1.1e-12"), (0, 5, "1.1e-10"),
                                (1, 6, "nan"), (1, 7, "inf")]:
            altered = lines.copy()
            tokens = altered[row].split()
            tokens[col] = value
            altered[row] = " ".join(tokens)
            with self.subTest(row=row, col=col, value=value), self.assertRaises(ValueError):
                fit_records(altered, 8, blocks)
        blocks[0]["edit_energy"] = 1.1e-12
        with self.assertRaisesRegex(ValueError, "energy jump"):
            fit_records(lines, 8, blocks)

    def test_standalone_workers_enter_the_requested_team(self):
        for label, expected in (("pilot", "serial"), ("pilot-fine", "rayon-3"),
                                ("coarse-4", "rayon-4"), ("serial", "rayon-4"),
                                ("pilot-mpi", "2"), ("duo", "2")):
            tasks, _, threads = configuration("live", label)[3:6]
            with self.subTest(case=label):
                self.assertEqual(driver_mode(tasks, threads), expected)
        self.assertEqual(driver_mode(2, 1), "1")

    def test_launcher_respects_pilot_and_resume_dependencies(self):
        calls = []

        def record(args, **kwargs):
            calls.append(args)
            return str(len(calls))+";pilot\n"

        with tempfile.TemporaryDirectory() as work, patch("run_live.subprocess.check_output", record):
            root = Path(work)/"cases"
            submit(root, Path(__file__), None)
            self.assertEqual(len(calls), 23)
            for group in ("plain", "live"):
                for file in (root/group).glob("*.id"):
                    job = int(file.read_text())
                    name = file.stem
                    law, _, _, ranks, nodes, threads, deps = configuration(group, name)
                    self.assertIn(f"--ntasks={ranks}", calls[job-1])
                    self.assertIn(f"--nodes={nodes}", calls[job-1])
                    self.assertIn(f"--cpus-per-task={threads}", calls[job-1])
                    if group == "plain":
                        self.assertEqual((threads, law), (1, "quarter"))
                    else:
                        self.assertEqual(threads, THREADS[name])
                    before = [(root/group/f"{key}.id").read_text().strip() for key in deps]
                    self.assertTrue(all(int(n) < job for n in before))
                    if deps:
                        self.assertIn("--dependency=afterok:"+":".join(before), calls[job-1])
            self.assertEqual(configuration("live", "prefix")[3:5], (2, 1))
            self.assertEqual(configuration("live", "duo")[3:5], (2, 2))
            self.assertEqual(configuration("live", "restart")[3:5], (4, 2))
            self.assertEqual(configuration("live", "restart")[-1], ["prefix"])
            self.assertEqual(configuration("plain", "serial")[-1],
                             ["pilot", "pilot-fine", "pilot-mpi"])


if __name__ == "__main__":
    unittest.main()
