"""Verify local polygon residency, endpoint traffic and numerical equivalence."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import endpoint_pair
import incident_rows
import incident_vertices
import motion_rows
import test_drift_sites as sites
import test_paired_endpoints as previous
from test_opening_support import compare_builds
import test_synchronized_polygons as polygons

SOURCE = "da36c65ab663c61d1cd0a141288e0006853522de"
BINARY = "6a9766119ca0aeaee6bc855c98077ded1a28d99284678cdf5a73fe21bb3f20e4"
RUNNER = "9e2686e921e6caddbbbd5baf7a2cfc078d24f54a11ea7570d62de31d8ec0f87f"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_incident_vertices").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for name in new:
        for measure in (polygons.census, sites.ledger, motion_rows.ledger):
            require(measure(old[name]) == measure(new[name]), "changed routing")
        left[name], right[name] = incident_rows.compare(old[name], new[name])
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class IncidentVertices(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "47eac34ee656b0c6d6e76be18de6d7a063e700ca0072061af1d5d558f1537055")
        self.assertEqual(sha(new), "00f72fd6eee6e5a2a564efa01dc70f2fa53a547aa56bdda5fee12c1b8e70e3b9")
        self.assertEqual(sha(DATA/"incident_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_resumed_polygon_row(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("POLYGONS 0 1 ")))
        with self.assertRaisesRegex(ValueError, "resident inventory"):
            replay(self.old, self.new)

    def test_product_does_not_publish(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("POLYGONS 1 1 512 2048 56")
        with self.assertRaisesRegex(ValueError, "resident inventory"):
            replay(self.old, self.new)

    def altered(self, name, column, delta, reason):
        rows = self.new["trial-n4-r8-t1"]["ranks"][1]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith(name+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column])+delta)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_changed_clock(self):
        self.altered("POLYGONS", 2, 1, "resident clock")

    def test_missing_polygon(self):
        self.altered("POLYGONS", 3, -1, "resident census")

    def test_changed_global_count(self):
        self.altered("POLYGONS", 4, 1, "resident census")

    def test_incomplete_digest(self):
        self.altered("POLYGONS", 5, 1, "peer digest traffic")

    def test_changed_import_bytes(self):
        self.altered("PAIRING", 6, 1, "modified clipping or routing")

    def test_wrong_work(self):
        self.altered("COST", 4, -1, "work or exchanges changed")

    def test_wrong_transport_charge(self):
        self.altered("COST", 5, 1, "work or exchanges changed")


class SlurmIncidentComparisons(unittest.TestCase):
    def setUp(self):
        archive = DATA/"slurm.json.gz"
        self.assertEqual(sha(archive), "74dc3fb86a1bcd53d68ff7845405323e6e2717278b5a99edcda3827405d50767")
        rows = gzip.decompress(archive.read_bytes()).splitlines(keepends=True)
        self.assertEqual([hashlib.sha256(r).hexdigest() for r in rows], [
            "7ec58da92e198a101aebdd7f51a292d2825016f09c4d927fa62d92091ef499ba",
            "8c61a6f5411d1f3edb357c8a5cb4de114d82b75d7927b4edadef81766ef9ee01",
            "3aa2ee72d68a45661ce3e6b41fdf1fb2bdc360ed1fac993387da63b0108cc5f9",
            "5a8667eebcf80feb4524097f2f6f5cdc174a069417f87cc9ebc5bc74d3b36824",
        ])
        self.samples = list(map(json.loads, rows[:3]))
        self.prior, self.trial = json.loads(rows[-1])
        reference = DATA/"two-nodes.json.gz"
        self.assertEqual(sha(reference), "746f828af61cbf649548013f9533fb8afdcc69d52404a8b0c557d1cfc50c54dd")
        self.references = list(map(json.loads, gzip.decompress(reference.read_bytes()).splitlines()))

    def check_mesh(self, old, new):
        self.assertEqual(old["shape"], new["shape"])
        self.assertEqual(old["source"], previous.SOURCE)
        self.assertEqual(new["source"], SOURCE)
        self.assertEqual(old["binary"], "52fa90fb6447e9f5db46c34ab1de7a9c0582794e5733e00eb4e59262df100ec7")
        self.assertEqual(new["binary"], "5f77a3bf833580b4393d1964cdcfcda3e8887ac1ad827264acfa06d4b510d4df")
        for doc, name in ((old, "endpoint_pair"), (new, "incident_vertices")):
            self.assertEqual(doc["nodes"], 2)
            self.assertEqual(doc["affinity"],
                             "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de")
            self.assertEqual(sha(HERE/(name+".py")), doc["audit"])
            self.assertEqual(sha(HERE/(name+".sh")), doc["script"])
        before = endpoint_pair.verify(old)
        after = incident_vertices.verify(new)
        self.assertEqual(before[:2], after[:2])
        self.assertEqual(before[3], after[3])
        self.assertLess(after[2], before[2])
        # Each rank receives the same support, certificate and moment data.
        # Only the metric payload and the new crossing checks may differ.
        for a, b, x, y, fan in zip(old["ranks"], new["ranks"], old["paired"],
                                   new["paired"], new["polygons"], strict=True):
            self.assertEqual(a[:6], b[:6])
            self.assertEqual(a[7], b[7])
            self.assertEqual(x[:4]+x[6:], y[:4]+y[6:])
            self.assertEqual((y[2], y[6]), (216*new["shape"][1]**3, 0))
            self.assertEqual(a[6]-b[6], x[5]-y[5]-fan[2], "unexplained traffic")
            self.assertLess(b[6], a[6])

    def test_mesh_samples(self):
        jobs = [(5235, 5237), (5234, 5238), (5233, 5239)]
        for old, new, pair in zip(self.references, self.samples, jobs, strict=True):
            self.assertEqual((old["job"], new["job"]), pair)
            self.check_mesh(old, new)

    def test_unreported_digest(self):
        self.samples[2]["polygons"][0][2] -= 32
        with self.assertRaisesRegex(AssertionError, "unexplained traffic"):
            self.check_mesh(self.references[2], self.samples[2])

    def test_face_on_idle_rank(self):
        self.samples[0]["polygons"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "resident polygons"):
            incident_vertices.verify(self.samples[0])

    def test_mixed_gas(self):
        old, new = self.prior, self.trial
        self.assertEqual(old["binary"], "bafabd1ccb49c8bf4346c0f93e8c912a6f12f52ae72830a413cc0d8f98fac634")
        self.assertEqual(new["binary"], "11b6fd09602fcba34fd0d5580d9ecb20953ff36359190abc150c642cd7518bcb")
        self.assertEqual([r["node"] for r in new["ranks"]], [0, 0, 1, 1])
        for a, b in zip(old["ranks"], new["ranks"], strict=True):
            self.assertEqual(a["node"], b["node"])
            self.assertEqual(a["cpus"], b["cpus"])
            self.assertEqual(len(a["cpus"]), 2)
        self.assertEqual(len({(r["node"], c) for r in new["ranks"] for c in r["cpus"]}), 8)
        for doc in (old, new):
            for rank in doc["ranks"]:
                self.assertEqual(len(rank["trace"]), 16)
                self.assertEqual(rank["trace"][-1].split()[-1], doc["checkpoint"])
        compare_checkpoints.histories(*incident_rows.compare(old, new))

        def unpack(doc, label):
            raw = gzip.decompress((DATA/"slurm"/(label+".bin.gz")).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), doc["checkpoint"])
            return raw
        self.assertEqual(compare_checkpoints.compare(
            unpack(old, "prior"), unpack(new, "trial"), old["binary"], new["binary"]), 11214)

    def test_idle_import(self):
        self.samples[0]["paired"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "idle receiver"):
            incident_vertices.verify(self.samples[0])

    def test_duplicate_producer(self):
        self.samples[2]["paired"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "publication coverage"):
            incident_vertices.verify(self.samples[2])


if __name__ == "__main__":
    unittest.main()
