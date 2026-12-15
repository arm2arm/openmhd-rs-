"""Recheck the incident geometry experiment and reject damaged traces."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import LOCAL_SOURCE, geometry, require, sha
from review_compact import summarize


REFERENCE = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_local_lloyd").resolve() / LOCAL_SOURCE[:10]
RUNNER = "0a272f7f66f3b7891925bbad10cacc7a15e95f52642dc6cd29ab79c100278b40"


def archived():
    checks = REFERENCE / "checks.json"
    require(sha(checks) == "941635c453a69347e70fbf8c3685c7e96756b6956203ea8769578b6a082e50cf", "build receipt")
    proof = json.loads(checks.read_bytes())
    for name, digest in {**proof["pins"], "release.json": proof["release"]}.items():
        require(sha(REFERENCE/name) == digest, "changed " + name)
    native = json.loads((REFERENCE/"verified.json").read_bytes())
    release = json.loads((REFERENCE/"release.json").read_bytes())
    jobs = json.loads(gzip.decompress((REFERENCE/"slurm.json.gz").read_bytes()))
    require(proof["source"] == native["revision"] == release["source"] == LOCAL_SOURCE
            and native["prior"] == "4d452ab547962f6ff7eac1d60404af89d35e4d4b"
            and native["tests"] == {"library": 201, "mesh": 7, "mpi-tests": 29}
            and native["new_warnings"] == 0 and native["common_warnings"] == 23
            and native["driver"] == jobs["gas"]["binary"]
            and native["faults"] == jobs["direct"]["binary"], "native release")
    require((proof["passed"], proof["failed"], proof["ignored"]) == (970, 0, 10)
            and [c["cmd"][1] for c in proof["commands"]] == ["fmt", "clippy", "test"]
            and all(c["status"] == 0 for c in proof["commands"])
            and release["passed"] is True and len(release["cases"]) == 10
            and len({c["workflow"] for c in release["cases"].values()}) == 10
            and release["orders"] == dict(periodic=[2.]*3, bounded=[2.]*3), "REANA checks")
    return jobs


class LocalLloyd(unittest.TestCase):
    def setUp(self):
        self.jobs = archived()

    def audit(self):
        return summarize(self.jobs, local=True, runner=RUNNER)

    def test_exact_traffic_and_restart(self):
        result = self.audit()
        self.assertEqual(result, json.loads((REFERENCE/"slurm-summary.json").read_bytes()))
        old, new = (result["irregular"][tag] for tag in ("owners", "local"))
        self.assertEqual((old["path_checks"], new["path_checks"]), (256, 256))
        self.assertEqual(new["path_bytes"], old["path_bytes"])
        self.assertEqual(new["transport_rows"], old["transport_rows"])
        self.assertEqual(old["received_bytes"]-new["received_bytes"],
                         old["prediction_bytes"]-new["prediction_bytes"])
        self.assertEqual(old["resident_cells"], [512]*4)
        self.assertEqual(new["resident_cells"], [128]*4)
        self.assertLess(max(new["incident_faces"]), min(old["incident_faces"]))
        self.assertTrue(all(new["peer_bytes"]))
        self.assertEqual(result["restart"]["restart"]["pending"], 32)
        self.assertEqual(result["small"]["owners"]["path_bytes"], 0)

    def test_truncated_coverage(self):
        lines = self.jobs["irregular"]["runs"]["local"]["reports"][0]["diagnostics"]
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
        lines = self.jobs["irregular"]["runs"]["local"]["reports"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("COST "))
        original = lines[i]
        for field, reason in ((4, "drift work"), (5, "unexplained traffic")):
            values = original.split()
            values[field] = str(int(values[field])+1)
            lines[i] = " ".join(values)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                self.audit()
            lines[i] = original

    def test_modified_incidence(self):
        lines = self.jobs["irregular"]["runs"]["local"]["reports"][0]["diagnostics"]
        i = next(i for i, line in enumerate(lines) if line.startswith("LLOYD 0 1 "))
        original = lines[i]
        for position, reason in ((3, "resident cells"), (4, "incident faces"),
                                 (5, "different face totals"), (7, "unexplained traffic")):
            values = original.split()
            values[position] = values[5] if position == 4 else str(int(values[position])+1)
            lines[i] = " ".join(values)
            with self.subTest(field=position), self.assertRaisesRegex(ValueError, reason):
                self.audit()
            lines[i] = original

    def test_fault_mode(self):
        self.jobs["direct"]["probes"][1] = self.jobs["direct"]["probes"][1].replace("LOCAL", "PROOFS")
        with self.assertRaisesRegex(ValueError, "fault controls"):
            self.audit()

    def test_missing_restart(self):
        self.jobs["restart"]["prefix"] = self.jobs["gas"]["job"]
        with self.assertRaisesRegex(ValueError, "restart parent"):
            self.audit()


class LocalInventory(unittest.TestCase):
    def measure(self, tag, body):
        result = dict(prediction_bytes=100)
        reports = [{"diagnostics": [f"LLOYD {i} 1 {body}"]} for i in range(4)]
        geometry(tag, {"ranks": 4, "reports": reports}, [1], result)
        return result

    def test_partition(self):
        full = self.measure("owners", "128 900 900 0 0")
        local = self.measure("local", "32 400 900 72 64000")
        self.assertEqual(full["prediction_bytes"], 100)
        self.assertEqual(local["prediction_bytes"], 256100)
        self.assertEqual(local["global_faces"], full["global_faces"])
        self.assertEqual(sum(local["resident_cells"]), 128)

    def test_false_locality(self):
        for row in ("128 400 900 72 64000", "32 900 900 72 64000", "32 400 900 97 64000",
                    "32 400 900 72 1000", "32 200 900 72 64000", "32 451 900 72 64000"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.measure("local", row)


if __name__ == "__main__":
    unittest.main()
