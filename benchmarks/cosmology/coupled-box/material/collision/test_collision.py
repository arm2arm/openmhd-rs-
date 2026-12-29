"""Synthetic controls for collision receipts, clocks and refinement diagnostics."""
import gzip
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

import collision as c


BINARY = "a"*64


def receipt():
    raw = b"END 1024\n"
    saved = gzip.compress(raw[:-1], mtime=0)
    job = dict(args=["timeout", "1800", "./solver", "collision", "64", "16"],
               cpu=1, threads=1, memory="2Gi", inputs={"solver": BINARY},
               resources=["x86_64", "1", "max 100000", "2147483648"],
               compression="gzip", return_code=0, trailing_lfs_removed=1,
               archived_sha256=sha256(saved).hexdigest(), output_sha256=sha256(raw).hexdigest())
    return raw, saved, job


def cases():
    records = {}
    for n, rho, p, q, delta in ((64, 8., 7., 3., 2.), (128, 4., 4., 1., 1.), (256, 2., 1., 2., .5)):
        for rate in (16, 32):
            errors = dict(rho=rho, p=p, q=q)
            if rate == 32:
                errors.update(rho=rho-delta, p=p+1)
            records[c.key(n, rate)] = dict(front=dict(l1=errors))
    return records


class Collision(unittest.TestCase):
    def test_receipt(self):
        raw, saved, job = receipt()
        self.assertEqual(c.packet(saved, job, BINARY, 64, 16), raw.decode("ascii"))
        for args in ((128, 16), (64, 32), (32, 16), (64, 64)):
            with self.assertRaises(ValueError):
                c.packet(saved, job, BINARY, *args)
        for change in (dict(args=job["args"][2:]), dict(memory="1Gi"), dict(cpu=2), dict(threads=0),
                       dict(return_code=1), dict(inputs={"solver": "f"*64}), dict(compression="plain"),
                       dict(resources=["x86_64", "1", "max 100000", "1073741824"]),
                       dict(resources=["x86_64", "4", "max 100000", "2147483648"]),
                       dict(archived_sha256="b"*64), dict(output_sha256="c"*64),
                       dict(trailing_lfs_removed=0), dict(trailing_lfs_removed=True)):
            with self.assertRaises(ValueError):
                c.packet(saved, dict(job, **change), BINARY, 64, 16)
        with self.assertRaises(ValueError):
            c.packet(saved+b"extra", job, BINARY, 64, 16)

    def test_inventory(self):
        jobs = {k: {} for k in c.CASES}
        archives = {k+".txt.gz" for k in jobs}
        jobs.update(test_clock={}, collision_reader={})
        meta = dict(binaries={"sheet-force": BINARY}, revision="f"*40,
                    profile="release", lto="off", codegen_units=16, runs=jobs)
        self.assertEqual(len(archives), 6)
        self.assertEqual(c.inventory(meta, archives), BINARY)
        for wrong in (archives-{"collision-64-16.txt.gz"}, archives|{"collision-256-64.txt.gz"}):
            with self.assertRaises(ValueError):
                c.inventory(meta, wrong)
        for change in (dict(profile="debug"), dict(revision="short"), dict(lto="on"),
                       dict(runs={**jobs, "collision-32-16": {}}),
                       dict(runs={k: v for k, v in jobs.items() if k != "collision-256-32"})):
            with self.assertRaises(ValueError):
                c.inventory(dict(meta, **change), archives)
        with self.assertRaises(ValueError):
            json.loads('{"runs": {}, "runs": {}}', object_pairs_hook=c.unique)

    def test_changes(self):
        data = cases()
        changes = c.changes(data, "collision-64-16", "collision-64-32")
        self.assertEqual(changes["signed"], dict(rho=-2., p=1., q=0.))
        self.assertEqual(changes["absolute"], dict(rho=2., p=1., q=0.))
        self.assertEqual(changes["l1_decreased"], dict(rho=True, p=False, q=False))
        with self.assertRaises(ValueError):
            c.decreasing([changes])

    def test_diagnostics(self):
        data = cases()
        report = c.diagnostics(data)
        self.assertEqual(len(report["grid_changes"]), 4)
        self.assertEqual(len(report["clock_changes"]), 3)
        self.assertEqual(report["clock_change_strictly_decreasing_with_grid"],
                         dict(rho=True, p=False, q=False))
        for rate in ("16", "32"):
            trend = report["grid_trends"][rate]
            self.assertEqual(trend["l1_strictly_decreasing"], dict(rho=True, p=True, q=False))
            self.assertEqual(trend["absolute_change_strictly_decreasing"],
                             dict(rho=True, p=False, q=True))
        self.assertNotIn("passed", report)
        del data["collision-128-32"]
        with self.assertRaises(ValueError):
            c.diagnostics(data)

    def test_replay(self):
        # A static synthetic profile with no pressure drop is still a valid
        # input to the diagnostic. It cannot confer an engineering pass.
        n, rate, steps = 64, 16, 1024
        rows = [(i/n, 0. if i in (0, n//2) else (9/8 if i < n//2 else -9/8), .9/n)
                for i in range(n)]
        frames = {j: rows for j in range(0, steps+1, 32)}
        summary = dict(n=n, rate=rate, steps=steps, passed=True)
        with patch.object(c.balance, "read", return_value=(summary, frames)) as read:
            result = c.case("fixture", n, rate)
            read.assert_called_once_with("fixture", n, rate)
            self.assertEqual(result["balance"], summary)
            self.assertEqual(result["steps"], steps)
            self.assertEqual(result["front"]["simultaneous_steps"], [])
            self.assertEqual(result["front"]["counts"]["right"], {"no_drop": 32})
            self.assertGreater(result["front"]["l1"]["rho"], 0.)
            with patch.object(c.front, "measure", return_value=dict(l1=dict(rho=0., p=0., q=float("nan")))):
                with self.assertRaises(ValueError):
                    c.case("fixture", n, rate)
        for wrong in (dict(summary, passed=False), dict(summary, rate=32), dict(summary, steps=16)):
            with patch.object(c.balance, "read", return_value=(wrong, frames)):
                with self.assertRaises(ValueError):
                    c.case("fixture", n, rate)


if __name__ == "__main__":
    unittest.main()
