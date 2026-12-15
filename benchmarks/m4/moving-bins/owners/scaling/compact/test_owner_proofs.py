"""Cross-check compact and owner-reduced openings and reject damaged evidence."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import PROOF_SOURCE, require, sha
from review_compact import summarize


REFERENCE = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_owner_proofs").resolve() / PROOF_SOURCE[:10]
RUNNER = "68ddb5e759b7cea4644662876473d0566258c1ca4a3808be233786758c2b828b"


def archived():
    checks = REFERENCE / "checks.json"
    require(sha(checks) == "a56d5aad82554eb5e49376a1c2046da516a8b548a805900b2ca8882ecf4c2d81", "build receipt")
    proof = json.loads(checks.read_bytes())
    for name, digest in {**proof["pins"], "release.json": proof["release"]}.items():
        require(sha(REFERENCE/name) == digest, "changed " + name)
    native = json.loads((REFERENCE/"verified.json").read_bytes())
    release = json.loads((REFERENCE/"release.json").read_bytes())
    jobs = json.loads(gzip.decompress((REFERENCE/"slurm.json.gz").read_bytes()))
    require(proof["source"] == native["revision"] == release["source"] == PROOF_SOURCE
            and native["prior"] == "a6a84f353889d2708bc23fdb985b9ae745f36b47"
            and native["tests"] == {"library": 201, "mesh": 5, "mpi-tests": 28}
            and native["new_warnings"] == 0 and native["common_warnings"] == 23
            and native["driver"] == jobs["gas"]["binary"]
            and native["faults"] == jobs["direct"]["binary"], "native release")
    require((proof["passed"], proof["failed"], proof["ignored"]) == (968, 0, 10)
            and [c["cmd"][1] for c in proof["commands"]] == ["fmt", "clippy", "test"]
            and all(c["status"] == 0 for c in proof["commands"])
            and release["passed"] is True and len(release["cases"]) == 10
            and len({c["workflow"] for c in release["cases"].values()}) == 10
            and release["orders"] == dict(periodic=[2.]*3, bounded=[2.]*3), "REANA checks")
    return jobs


class OwnerProofs(unittest.TestCase):
    def setUp(self):
        self.jobs = archived()

    def audit(self):
        return summarize(self.jobs, owner_proofs=True, runner=RUNNER)

    def test_exact_traffic_and_restart(self):
        result = self.audit()
        self.assertEqual(result, json.loads((REFERENCE/"slurm-summary.json").read_bytes()))
        old, new = (result["irregular"][tag] for tag in ("compact", "owners"))
        self.assertEqual((old["path_checks"], new["path_checks"]), (256, 256))
        self.assertEqual((old["path_bytes"], new["path_bytes"]), (38784, 2784))
        self.assertEqual(old["received_bytes"]-new["received_bytes"], 36000)
        self.assertEqual((old["path_rows_per_rank"], new["path_rows_per_rank"]), (64, 4))
        self.assertEqual([x-y for x, y in zip(old["transport_rows"], new["transport_rows"])], [60]*4)
        self.assertEqual(result["restart"]["restart"]["pending"], 32)
        self.assertEqual(result["small"]["owners"]["path_bytes"], 0)

    def test_truncated_coverage(self):
        lines = self.jobs["irregular"]["runs"]["owners"]["reports"][0]["diagnostics"]
        for field in (4, 7, 8):
            i = next(i for i, s in enumerate(lines) if s.startswith("WINDOW 0 1 "))
            original = lines[i]
            values = original.split()
            values[field] = str(int(values[field])-1)
            lines[i] = " ".join(values)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "prediction coverage"):
                self.audit()
            lines[i] = original

    def test_extra_row_or_byte(self):
        lines = self.jobs["irregular"]["runs"]["owners"]["reports"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("COST "))
        original = lines[i]
        for field, reason in ((4, "drift work"), (5, "unexplained traffic")):
            values = original.split()
            values[field] = str(int(values[field])+1)
            lines[i] = " ".join(values)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                self.audit()
            lines[i] = original

    def test_fault_mode(self):
        self.jobs["direct"]["probes"][1] = self.jobs["direct"]["probes"][1].replace("PROOFS", "COMPACT")
        with self.assertRaisesRegex(ValueError, "fault controls"):
            self.audit()

    def test_missing_restart(self):
        self.jobs["restart"]["prefix"] = self.jobs["gas"]["job"]
        with self.assertRaisesRegex(ValueError, "restart parent"):
            self.audit()


if __name__ == "__main__":
    unittest.main()
