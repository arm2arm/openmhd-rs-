"""Audit stored MPI results, retaining the insufficient two-rank coverage."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import verify_density
import verify_owners

DATA = Path(__file__).resolve().parents[3] / "tests/reference/m4_adaptation/6968b3bd5f"
ARCHIVE = {
    "owner": "6013d98cc752bb325e041e306c0cd57bafb47a35366fa146dd72b38d7c6c6eb6",
    "density": "98b8be24b6d8d66e9d9878fd9658becafb8b0bfd7de20401cbf21e6edeba26d7",
}


class Replay(unittest.TestCase):
    def reduce(self, name, reader):
        path = DATA / f"{name}-traces.zip"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), ARCHIVE[name])
        with ZipFile(path) as archive, TemporaryDirectory() as output:
            archive.extractall(output)
            measured = reader(Path(output))
        self.assertEqual(measured, json.loads((DATA / f"{name}-results.json").read_bytes()))
        return measured

    def test_owner_restart(self):
        measured = self.reduce("owner", verify_owners.inspect)
        direct = measured["segments"]["direct"]
        self.assertEqual(direct["commits"], [112, 112, 66, 98])
        self.assertEqual(sum(r["sent_pending"] for r in direct["windows"]), 34)

    def test_density_with_missing_prefix_coverage(self):
        measured = self.reduce("density", verify_density.inspect)
        self.assertEqual(measured["pending_coverage"],
                         {"prefix": False, "pilot-mpi": True, "direct": True, "restart": True})
        expected = {"prefix": (228, 0), "pilot-mpi": (76, 32),
                    "direct": (1228, 500), "restart": (628, 236)}
        for key, segment in measured["segments"].items():
            counts = tuple(sum(w[field] for w in segment["windows"])
                           for field in ("sent", "sent_pending"))
            self.assertEqual(counts, expected[key])
        histories = measured["histories"]
        for report in histories.values():
            self.assertEqual(report["counts"], {"Split": 11, "Merge": 3, "Keep": 2})
            self.assertEqual(report["exceedances"], dict.fromkeys(verify_density.DIV, 48))
            self.assertGreater(report["sum_edit"], .0026)
        for mixed, fine in zip(histories["serial"]["blocks"], histories["fine"]["blocks"]):
            for field in ("action", "target", "site", "cells"):
                self.assertEqual(mixed[field], fine[field])


if __name__ == "__main__":
    unittest.main()
