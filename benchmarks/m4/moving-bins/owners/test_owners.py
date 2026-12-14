"""Replay the exact Slurm matrix, with negative controls on the rank logs."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from audit import verify


ROOT = Path(__file__).resolve().parents[4]
SOURCE = "c39e6bdc7a69f7b9a94500a9daf6d9840e87fedc"
ARCHIVE = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
CASES = {
    2042: ("irregular-mixed", 4, 8),
    2043: ("wave-mixed", 4, 16),
    2044: ("gas-mixed", 4, 12),
    2045: ("wave-deep", 6, 14),
    2046: ("wave-deep", 4, 8),
    2049: ("wave-mixed", 4, 96),
}


def packet(job):
    return json.loads(gzip.decompress((ARCHIVE / f"{job}.json.gz").read_bytes()))


class OwnerAudit(unittest.TestCase):
    def test_complete_matrix(self):
        manifest = json.loads((ARCHIVE / "checks.json").read_bytes())
        self.assertEqual(manifest["source"], SOURCE)
        self.assertEqual(set(manifest["archives"]), {str(job) for job in CASES})
        for name, pin in manifest["sources"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), pin)
        endpoints = {}
        for job, (case, small, large) in CASES.items():
            run = packet(job)
            entry = manifest["archives"][str(job)]
            data = (ARCHIVE / f"{job}.json.gz").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
            self.assertEqual((run["source"], run["binary"], run["job"]), (SOURCE, manifest["binary"], job))
            result = verify(run)
            self.assertEqual(result, entry["summary"])
            self.assertEqual((result["case"], *result["ranks"]), (case, small, large))
            self.assertEqual(result["final"], endpoints.setdefault(case, result["final"]))
            # At 4 and 8 ranks the four-bin workload happens to have exactly
            # the original cuts. Empty Alltoallv payloads are intentional.
            for tag in ("prefix", "direct"):
                if job == 2046:
                    self.assertEqual(result[tag]["sent"], 0)
                else:
                    self.assertGreater(result[tag]["sent_pending"], 0)
                    self.assertLess(result[tag]["payload_bytes"], result[tag]["full_bytes"])

    def test_reject_incomplete_or_corrupt_transfers(self):
        good = packet(2045)
        for fault in ("rank", "pending", "receipt", "processor", "tick", "halo", "digest", "count"):
            with self.subTest(fault=fault):
                run = deepcopy(good)
                segment = run["segments"]["restart"]
                reports = segment["reports"]
                if fault == "rank":
                    reports.pop()
                elif fault == "pending":
                    words = reports[0]["trace"].splitlines()
                    row = words[0].split()
                    row[3] = str(int(row[3]) + 1)
                    reports[0]["trace"] = "\n".join([" ".join(row), *words[1:]])
                elif fault == "receipt":
                    segment["checkpoint"] = "0" * 64
                elif fault == "processor":
                    reports[0].update(node=reports[1]["node"], cpus=reports[1]["cpus"])
                elif fault == "tick":
                    reports[0]["trace"] = reports[0]["trace"].replace("TICK 0 1 ", "TICK 0 2 ", 1)
                elif fault == "halo":
                    reports[0]["halo"][0] = reports[0]["halo"][0].replace("mode=sparse", "mode=full")
                elif fault == "digest":
                    lines = reports[0]["trace"].splitlines()
                    lines[1] = lines[1][:-64] + "0" * 64
                    reports[0]["trace"] = "\n".join(lines)
                else:
                    segment["ranks"] += 1
                with self.assertRaises(ValueError):
                    verify(run)


if __name__ == "__main__":
    unittest.main()
