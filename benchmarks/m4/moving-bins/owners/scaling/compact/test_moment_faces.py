"""Replay retained surface moments against the independent support and sweep records."""
from contextlib import redirect_stdout
import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import submit_dyadic
from dyadic import MOMENT_SOURCE, sha, summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_moment_faces").resolve() / MOMENT_SOURCE[:10]
RUNNER = "5857fc4a9e3b968d89b08d185a5f6860e34b1b42277365d3e21a37a6c652eb5c"


class MomentFaces(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "0b2eee6f697968d4d89097296bec3f9c4c1175b54b6d1a27fe9e0163ec6131a5")
        self.jobs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.jobs, RUNNER, MOMENT_SOURCE)

    def test_histories_and_coverage(self):
        result = self.review()
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "9171a8640c9cf55934ecad91f6433074f5f6ceef007269984001abd580e7269c")
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.jobs.values()}, {4599, 4600, 4601, 4602, 4603, 4604})
        for case, total in (("irregular", 537), ("small", 1536)):
            full = result[case]["shared"]
            local = result[case]["incident"]
            self.assertEqual(full["swept"], 16*total)
            self.assertEqual(local["mixed_ticks"], 12)
            self.assertEqual(local["polygon_rates"], local["support_faces"])
            self.assertEqual(local["retained"], full["retained"])
            for direct, extra, stored in zip(local["support_faces"], local["transpose_only"],
                                             local["moment_faces"], strict=True):
                self.assertGreater(extra, 0)
                self.assertEqual(stored, direct + extra)
                self.assertLessEqual(stored, full["swept"])
            expected_counts = {"irregular":[8592,8592,8592,8592],"small":[22020,21336,21336,22020]}
            self.assertEqual(local["moment_faces"], expected_counts[case])
        restart = result["restart"]["restart"]
        self.assertEqual(restart["pending"], 32)
        self.assertEqual(restart["mixed_ticks"] + result["prefix"]["prefix"]["mixed_ticks"], 12)

    def diagnostics(self, case="irregular", tag="incident"):
        return self.jobs[case]["runs"][tag]["reports"][0]["diagnostics"]

    def change(self, index, value, message, case="irregular", step=1):
        lines = self.diagnostics(case)
        pos = next(i for i, line in enumerate(lines) if line.startswith(f"MOMENTS 0 {step} "))
        original = lines[pos]
        row = original.split()
        row[index] = str(value)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, message):
            self.review()
        lines[pos] = original

    def test_missing_and_stale(self):
        self.change(1, 1, "moment step")
        self.change(2, 2, "moment step")
        lines = self.diagnostics("restart", "restart")
        lines.pop(next(i for i, line in enumerate(lines) if line.startswith("MOMENTS ")))
        with self.assertRaisesRegex(ValueError, "moment clock"):
            self.review()

    def test_reject_wrong_support_and_global_counts(self):
        self.change(3, 0, "moment route")
        self.change(6, 0, "moment route")
        self.change(3, 0, "moment route", case="small", step=4)

    def test_reject_omitted_columns_or_overcount(self):
        self.change(4, -1, "moment inventory")
        self.change(4, 0, "moment inventory", case="small")
        self.change(5, 0, "moment inventory")
        self.change(5, 538, "moment inventory", step=4)

    def test_control_cannot_report_a_restricted_inventory(self):
        self.diagnostics("small", "shared").append("MOMENTS 0 1 4 0 4 1536")
        with self.assertRaisesRegex(ValueError, "moment clock"):
            self.review()

    def test_reject_unknown_solver(self):
        self.jobs["restart"]["source"] = "0"*40
        with self.assertRaisesRegex(ValueError, "source, runner or executable"):
            self.review()


class Allocations(unittest.TestCase):
    def commands(self, *args):
        jobs = []
        def fake_submit(cmd, text):
            self.assertTrue(text)
            self.assertEqual(cmd[0], "sbatch")
            jobs.append(cmd)
            return str(100+len(jobs))
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(submit_dyadic, "Path", side_effect=lambda name: Path(folder)/name), \
                patch("sys.argv", ["submit_dyadic.py", "99", *args]), \
                patch("submit_dyadic.subprocess.check_output", side_effect=fake_submit), \
                redirect_stdout(io.StringIO()):
            submit_dyadic.main()
            parents = (Path(folder)/"dyadic.jobs").read_text()
        return parents, [next(a.split("afterok:")[1] for a in c
                              if a.startswith("--dependency=")) for c in jobs]

    def test_one_pair_preserves_scientific_parents(self):
        full, normal = self.commands()
        staged, limited = self.commands("--one-pair")
        self.assertEqual(full, staged)
        self.assertEqual(len(full.splitlines()), 6)
        self.assertEqual(normal, ["99", "99", "101", "102", "101", "101:105"])
        self.assertEqual(limited, ["99", "99", "101:102", "102:103", "101:104", "101:105"])


if __name__ == "__main__":
    unittest.main()
