"""Compare incident endpoint pairs to the complete replay on fixed fixtures."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import endpoint_pair
import endpoint_rows
import motion_rows
import test_drift_sites as sites
import test_mixed_motion as previous
from test_opening_support import compare_builds
import test_synchronized_polygons as polygons

SOURCE = "8c7cb16a4ecc443d9204c2c61a10f97933b6f48c"
BINARY = "c6ce721de4f46af32056b5408b574440d4e4e619c091692d074054084ec4f2af"
RUNNER = "a85da25cefa3f91adefe3e9846dc98cd43292907229694ebd961ec8486bad14e"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_paired_endpoints").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for name in new:
        for measure in (polygons.census, sites.ledger, motion_rows.ledger):
            require(measure(old[name]) == measure(new[name]), "changed routing")
        left[name] = endpoint_rows.equivalent(old[name], False)
        right[name] = endpoint_rows.equivalent(new[name], True)
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class PairedEndpoints(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "e56803643b605cdbe94138f88d80463311aa6987cb87d5bb9c04388c2f98be13")
        self.assertEqual(sha(new), "47eac34ee656b0c6d6e76be18de6d7a063e700ca0072061af1d5d558f1537055")
        self.assertEqual(sha(DATA/"endpoint_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_resumed_publication(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("PAIRING 0 1 ")))
        with self.assertRaisesRegex(ValueError, "pairing coverage"):
            replay(self.old, self.new)

    def test_product_does_not_publish(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("PAIRING 1 1 512 2048 0 56 0 1536 0 0 0 0 0")
        with self.assertRaisesRegex(ValueError, "pairing coverage"):
            replay(self.old, self.new)

    def altered(self, name, column, delta, reason):
        rows = self.new["trial-n4-r8-t1"]["ranks"][1]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith(name+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column])+delta)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_wrong_owned_count(self):
        self.altered("PAIRING", 3, 1, "pairing owners")

    def test_missing_incidence(self):
        self.altered("PAIRING", 4, -1, "paired incident faces")

    def test_stale_moment(self):
        self.altered("PAIRING", 7, 1, "moment or retry census")

    def test_fictitious_certificate(self):
        self.altered("PAIRING", 13, 1, "certificate total")

    def test_extra_publication(self):
        self.altered("PAIRING", 9, 1, "metric distribution")

    def test_missing_vote(self):
        self.altered("COST", 4, -1, "work or exchanges changed")

    def test_wrong_transport_charge(self):
        self.altered("COST", 5, 1, "work or exchanges changed")


class SlurmEndpointComparisons(unittest.TestCase):
    def setUp(self):
        archive = DATA/"slurm.json.gz"
        self.assertEqual(sha(archive), "7106ebf6173d1922aeb1bab9a754718c5cbd5d114cb8539f1ff79f12f21f102b")
        rows = gzip.decompress(archive.read_bytes()).splitlines(keepends=True)
        self.assertEqual([hashlib.sha256(r).hexdigest() for r in rows], [
            "2f44d17b5b9e3a3dfcae79abc8504577719f3c79df0a8959b5ecbf0ae7cb2b7e",
            "ff3324ec705d18f23f4386ff5ad6b0b9bf501be4097830e750f43794976ade7b",
            "cfd818b65db87a02fa351e3f01527881f372a523cccfdca7cc28d8be8c9eb8c8",
            "c381e14029b76160ec9fda734078d77bf6679c7dba621f69824d63e50ffed57f",
        ])
        self.samples = list(map(json.loads, rows[:3]))
        self.prior, self.trial = json.loads(rows[-1])

    def test_mesh_samples(self):
        expected = [[64, 510, 960242, 286416], [512, 4069, 7013679, 2284584],
                    [1728, 32746, 119848458, 42897232]]
        for j, (report, row) in enumerate(zip(self.samples, expected, strict=True)):
            self.assertEqual(report["job"], 5227+j)
            self.assertEqual(report["source"], SOURCE)
            self.assertEqual(report["nodes"], 1)
            self.assertEqual(report["binary"],
                             "52fa90fb6447e9f5db46c34ab1de7a9c0582794e5733e00eb4e59262df100ec7")
            self.assertEqual(report["affinity"],
                             "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de")
            self.assertEqual(sha(HERE/"endpoint_pair.py"), report["audit"])
            self.assertEqual(sha(HERE/"endpoint_pair.sh"), report["script"])
            self.assertEqual(endpoint_pair.verify(report), row)
            for pair in report["paired"]:
                self.assertEqual((pair[2], pair[6]), (216*report["shape"][1]**3, 0))

    def test_mixed_gas(self):
        old, new = self.prior, self.trial
        self.assertEqual(old["binary"], "9a7a5e3b9c0611e1cf8965044624b1f19bc6de6d49f41f0c3c472264c60e47e1")
        self.assertEqual(new["binary"], "bafabd1ccb49c8bf4346c0f93e8c912a6f12f52ae72830a413cc0d8f98fac634")
        for a, b in zip(old["ranks"], new["ranks"], strict=True):
            self.assertEqual(a["cpus"], b["cpus"])
            self.assertEqual(len(a["cpus"]), 2)
        self.assertEqual(len({c for r in new["ranks"] for c in r["cpus"]}), 8)
        for doc in (old, new):
            for rank in doc["ranks"]:
                self.assertEqual(len(rank["trace"]), 16)
                self.assertEqual(rank["trace"][-1].split()[-1], doc["checkpoint"])
        compare_checkpoints.histories(endpoint_rows.equivalent(old, False),
                                      endpoint_rows.equivalent(new, True))
        def unpack(doc, label):
            raw = gzip.decompress((DATA/"slurm"/(label+".bin.gz")).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), doc["checkpoint"])
            return raw
        self.assertEqual(compare_checkpoints.compare(
            unpack(old, "prior"), unpack(new, "trial"), old["binary"], new["binary"]), 11214)

    def test_idle_import(self):
        self.samples[0]["paired"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "idle receiver"):
            endpoint_pair.verify(self.samples[0])

    def test_duplicate_producer(self):
        self.samples[2]["paired"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "publication coverage"):
            endpoint_pair.verify(self.samples[2])


if __name__ == "__main__":
    unittest.main()
