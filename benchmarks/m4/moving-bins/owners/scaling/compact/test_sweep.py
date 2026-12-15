"""Recheck the finite-time ledgers and test rejection of damaged MPI receipts."""
import json
from pathlib import Path
import unittest

from sweep import REFERENCE, SOURCE, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference").resolve()


class LocalSweeps(unittest.TestCase):
    def setUp(self):
        path = DATA / "m3_local_sweeps" / SOURCE[:10] / "matrix.json"
        previous = DATA / "m3_local_motion/a32ee4bb32/matrix.json"
        self.assertEqual(sha(path), "77f2d56b5603d615b0276c02f95900c4cc5c76d431a206b727857e908febadcc")
        self.assertEqual(sha(previous), REFERENCE)
        self.raw = json.loads(path.read_bytes())
        self.prior = json.loads(previous.read_bytes())
        self.records = self.raw["records"]
        self.cases = {r["case"]: r for r in self.records}
        self.case = self.cases["irregular 16 32 1"]

    def test_sweep_matrix(self):
        self.assertEqual(self.raw["build"], 4372)
        self.assertEqual(self.raw["runner"], "6b30ad4d59054945dfcb1b0779e9ad3f3204ee7c")
        self.assertEqual(self.raw["reference"], REFERENCE)
        self.assertEqual(self.raw["launch"], sha(HERE/"sweep.sh"))
        self.assertEqual(self.case["reader"], sha(HERE/"sweep.py"))
        self.assertEqual(self.case["verifier"], sha(HERE/"motion.py"))
        self.assertEqual(self.case["collector"], sha(HERE/"supported.py"))
        self.assertEqual(self.case["binary"], "b4068b94203779d87326729add040493b03443f1685cd897bfcdc8fd59e1fbf4")
        for key in ("features", "toolchain", "affinity"):
            self.assertEqual(self.raw[key], self.prior[key])
        self.assertEqual({r["job"] for r in self.records}, set(range(4382, 4397)))
        summary = summarize(self.records, self.prior)
        self.assertEqual(self.raw["summary"], summary)
        for mesh in summary.values():
            for stage in mesh.values():
                for key in ("correction", "exchange", "increment", "condition_error", "unequal"):
                    self.assertEqual(stage[key], 0)
        self.assertEqual(summary["irregular 16"]["heun"]["written"], 38626)

    def test_changed_ledger(self):
        row = self.case["sweeps"]["heun"][0]
        for field in ("rank", "cells", "start", "end", "incident", "written", "born", "lost"):
            row[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(self.case, self.prior)
            row[field] -= 1

    def test_invalid_errors(self):
        row = self.case["sweeps"]["euler"][0]
        for field in ("correction", "exchange", "increment", "uniform", "gcl", "condition_error"):
            before = row[field]
            for bad in (float("nan"), -1e-20, 1.01e-10):
                row[field] = bad
                with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                    verify(self.case, self.prior)
            row[field] = before

    def test_missing_idle_rank(self):
        case = self.cases["product 1 4 1"]
        rows = case["sweeps"]["euler"]
        rows.pop(next(i for i, row in enumerate(rows) if not row["cells"]))
        with self.assertRaisesRegex(ValueError, "missing ledger"):
            verify(case, self.prior)

    def test_missing_contact_and_wrong_writer(self):
        for stage in self.case["sweeps"].values():
            stage[0]["born"] -= 1
        with self.assertRaises(ValueError):
            verify(self.case, self.prior)

    def test_dense_disagreement(self):
        case = self.cases["product 4 4 1"]
        case["sweeps"]["heun"][0]["unequal"] = 1
        with self.assertRaises(ValueError):
            verify(case, self.prior)

    def test_rank_dependent_solution(self):
        self.case["sweeps"]["heun"][0]["digest"] = "0"*64
        with self.assertRaisesRegex(ValueError, "rank or thread dependence"):
            summarize(self.records, self.prior)

    def test_wrong_motion_or_duplicate_job(self):
        self.case["rates"][0]["payload"] += 1
        with self.assertRaisesRegex(ValueError, "rates"):
            verify(self.case, self.prior)
        self.case["job"] = self.records[0]["job"]
        with self.assertRaisesRegex(ValueError, "provenance"):
            summarize(self.records, self.prior)


if __name__ == "__main__":
    unittest.main()
