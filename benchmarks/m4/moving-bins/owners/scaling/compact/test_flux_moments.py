"""Verify face tensor residency and receipts across both MPI implementations."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import flux_moments
import flux_rows
import incident_vertices
import motion_rows
import test_drift_sites as sites
import test_incident_vertices as previous
from test_opening_support import compare_builds
import test_synchronized_polygons as polygons

SOURCE = "218b245c37ce46d954b1187863e8e98fa1bbb4ec"
BINARY = "3f01027730d2f931554989ed99370f92a163ed52054400c28a674192955fced1"
RUNNER = "f7b9bc9b41bdcc276e1a3259ea6c219c122292d33c8af31eedf003297550a936"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_flux_moments").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for name in new:
        for measure in (polygons.census, sites.ledger, motion_rows.ledger):
            require(measure(old[name]) == measure(new[name]), "changed routing")
        left[name], right[name] = flux_rows.compare(old[name], new[name])
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class FluxMoments(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "00f72fd6eee6e5a2a564efa01dc70f2fa53a547aa56bdda5fee12c1b8e70e3b9")
        self.assertEqual(sha(new), "f37910632bef7e001cdd0b89d510ddad933cbd523f2369a0c8109cb881e6f755")
        self.assertEqual(sha(DATA/"flux_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_resumed_moments(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("TENSORS 0 1 ")))
        with self.assertRaisesRegex(ValueError, "tensor coverage"):
            replay(self.old, self.new)

    def test_product_does_not_publish(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("TENSORS 1 1 512 8 2 56")
        with self.assertRaisesRegex(ValueError, "tensor coverage"):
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
        self.altered("TENSORS", 2, 1, "tensor clock")

    def test_missing_tensor(self):
        self.altered("TENSORS", 3, -1, "moment residency")

    def test_bad_receipt(self):
        self.altered("TENSORS", 6, 1, "moment charge")

    def test_changed_payload(self):
        self.altered("PAIRING", 9, 1, "tensor payload")

    def test_edited_incidence(self):
        self.altered("PAIRING", 6, 1, "changed clipping")

    def test_discarded_polygon(self):
        self.altered("POLYGONS", 3, -1, "altered polygon checks")

    def test_wrong_work(self):
        self.altered("COST", 4, -1, "work or exchanges changed")

    def test_wrong_transport_charge(self):
        self.altered("COST", 5, 1, "work or exchanges changed")


class SlurmFluxComparisons(unittest.TestCase):
    def setUp(self):
        archive = DATA/"slurm.json.gz"
        self.assertEqual(sha(archive), "954d3d4a1eb301a887777681214f5b10f16969d0ed6c10abbef6a944d7578e14")
        rows = gzip.decompress(archive.read_bytes()).splitlines(keepends=True)
        self.assertEqual([hashlib.sha256(r).hexdigest() for r in rows], [
            "424f90e8d840a0b359ca9913e79480723a04c6a51187019782fc00677128da7a",
            "17081b39eb0bb66e2d0c62404ac513fcb6addf961a236dd1dbefa123325c54c3",
            "36b6cace3040a1f10edc4cc2fbc8fa187f420f7dfe7be8f03c395ec6d371f1f1",
            "2dec155951f9b520cd9f5df5bc322955041f303a97cc63aff2bb4be52dd638a3",
        ])
        self.samples = list(map(json.loads, rows[:3]))
        self.prior, self.trial = json.loads(rows[-1])
        ref = previous.DATA/"slurm.json.gz"
        self.assertEqual(sha(ref), "74dc3fb86a1bcd53d68ff7845405323e6e2717278b5a99edcda3827405d50767")
        self.references = list(map(json.loads, gzip.decompress(ref.read_bytes()).splitlines()[:3]))

    def check_mesh(self, old, new):
        self.assertEqual(old["shape"], new["shape"])
        self.assertEqual(old["source"], previous.SOURCE)
        self.assertEqual(new["source"], SOURCE)
        self.assertEqual(old["binary"], "5f77a3bf833580b4393d1964cdcfcda3e8887ac1ad827264acfa06d4b510d4df")
        self.assertEqual(new["binary"], "cea334fc3986cd69412ddc7d7f17b6f51e8fc660702f7e0dbb991719ae54ad90")
        for doc, name in ((old, "incident_vertices"), (new, "flux_moments")):
            self.assertEqual(doc["nodes"], 2)
            self.assertEqual(doc["affinity"],
                             "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de")
            self.assertEqual(sha(HERE/(name+".py")), doc["audit"])
            self.assertEqual(sha(HERE/(name+".sh")), doc["script"])
        before = incident_vertices.verify(old)
        after = flux_moments.verify(new)
        self.assertEqual(old["polygons"], new["polygons"])
        self.assertEqual(before[:2], after[:2])
        self.assertEqual(before[3], after[3])
        self.assertLess(after[2], before[2])
        for a, b, x, y, t in zip(old["ranks"], new["ranks"], old["paired"],
                                 new["paired"], new["tensors"], strict=True):
            self.assertEqual(a[:6], b[:6])
            self.assertEqual(a[7], b[7])
            self.assertEqual(x[:4]+x[6:], y[:4]+y[6:])
            self.assertEqual((y[2], y[6]), (216*new["shape"][1]**3, 0))
            extra = x[4]-y[4]-49*y[3]
            self.assertTrue(0 <= extra <= 24*y[3] and extra % 24 == 0, "tensor width")
            self.assertEqual(a[6]-b[6], x[5]-y[5]-t[3], "unexplained traffic")
            self.assertLess(b[6], a[6])

    def test_mesh_samples(self):
        jobs = [(5237, 5253), (5238, 5254), (5239, 5255)]
        for old, new, pair in zip(self.references, self.samples, jobs, strict=True):
            self.assertEqual((old["job"], new["job"]), pair)
            self.check_mesh(old, new)

    def test_extra_receipt_traffic(self):
        self.samples[2]["tensors"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "moment charge"):
            self.check_mesh(self.references[2], self.samples[2])

    def test_unreported_traffic(self):
        self.samples[2]["ranks"][0][6] += 1
        with self.assertRaisesRegex(AssertionError, "unexplained traffic"):
            self.check_mesh(self.references[2], self.samples[2])

    def test_tensor_on_idle_rank(self):
        self.samples[0]["tensors"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "moment residency"):
            flux_moments.verify(self.samples[0])

    def test_missing_delivery(self):
        self.samples[2]["tensors"][0][1] -= 1
        with self.assertRaisesRegex(ValueError, "moment deliveries"):
            flux_moments.verify(self.samples[2])

    def test_mixed_gas(self):
        old, new = self.prior, self.trial
        self.assertEqual(old["binary"], "11b6fd09602fcba34fd0d5580d9ecb20953ff36359190abc150c642cd7518bcb")
        self.assertEqual(new["binary"], "e68c39398070b379bf4a76b23b6f8856dd4c6e230e7b24a228c1e0833b3777bc")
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
        compare_checkpoints.histories(*flux_rows.compare(old, new))

        def unpack(doc, label):
            raw = gzip.decompress((DATA/"slurm"/(label+".bin.gz")).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), doc["checkpoint"])
            return raw
        self.assertEqual(compare_checkpoints.compare(
            unpack(old, "prior"), unpack(new, "trial"), old["binary"], new["binary"]), 11214)

    def test_idle_import(self):
        self.samples[0]["paired"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "idle receiver"):
            flux_moments.verify(self.samples[0])

    def test_duplicate_producer(self):
        self.samples[2]["paired"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "publication coverage"):
            flux_moments.verify(self.samples[2])


if __name__ == "__main__":
    unittest.main()
