"""Verify clipping summaries, proof delivery and charges across both MPI implementations."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import clip_review
import flux_moments
import motion_rows
import review_rows
import test_drift_sites as sites
import test_flux_moments as previous
from test_opening_support import compare_builds
import test_synchronized_polygons as polygons

SOURCE = "81faf86739066d9d326e4088c7e736bd5ed3f7e2"
BINARY = "ad4ad5dafd6e069a6090fbde1f1d51e9dc2a48facd51c20ee698a63ae1940d62"
RUNNER = "3956e4045c78cbefd18b7f1a3181e5640f591102625051d2de852abeb02325f3"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_clip_review").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for name in new:
        for measure in (polygons.census, sites.ledger, motion_rows.ledger):
            require(measure(old[name]) == measure(new[name]), "changed routing")
        left[name], right[name] = review_rows.compare(old[name], new[name])
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class ClipReview(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "f37910632bef7e001cdd0b89d510ddad933cbd523f2369a0c8109cb881e6f755")
        self.assertEqual(sha(new), "133bd2bc219bf7f7d887181fed3d69e33c7e18a0809089a2806491ac5c134ef2")
        self.assertEqual(sha(DATA/"review_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_resumed_review(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("REVIEWS 0 1 ")))
        with self.assertRaisesRegex(ValueError, "review timing coverage"):
            replay(self.old, self.new)

    def test_product_does_not_publish(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("REVIEWS 1 1 1 512 384 0 3 89256")
        with self.assertRaisesRegex(ValueError, "review timing coverage"):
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
        self.altered("REVIEWS", 2, 1, "review clock")

    def test_wrong_rank(self):
        self.altered("REVIEWS", 1, 1, "review clock")

    def test_extra_tile(self):
        self.altered("REVIEWS", 3, 1, "review coverage")

    def test_extra_cell(self):
        self.altered("REVIEWS", 4, 1, "review coverage")

    def test_changed_charge(self):
        self.altered("REVIEWS", 8, 1, "review byte charge")

    def test_changed_pairing(self):
        self.altered("PAIRING", 9, 1, "clipping or surface route")

    def test_substituted_moment(self):
        self.altered("TENSORS", 3, -1, "clipping or surface route")

    def test_wrong_work(self):
        self.altered("COST", 4, -1, "work or exchanges changed")

    def test_wrong_transport_charge(self):
        self.altered("COST", 5, 1, "work or exchanges changed")


class SlurmClipComparisons(unittest.TestCase):
    def setUp(self):
        archive = DATA/"slurm.json.gz"
        self.assertEqual(sha(archive), "474eee1e75a29e916c44286396724e4d89fd74da11b9dd0f45d8e7da47f83b1d")
        rows = gzip.decompress(archive.read_bytes()).splitlines(keepends=True)
        self.assertEqual([hashlib.sha256(r).hexdigest() for r in rows], [
            "6b1afc4e6762160bb7df6b4610d13b48db99a0d39cf651d088a558e050ad12b5",
            "b085a1670e6ca054756b546ae4ae0b5967f1a6b97fcae4f02d7a2becc4f93b2b",
            "cd4de7cceb86154e178b2e37cfa9fd06e84c8f7c15b9370d16986b9a4bb9c2fa",
            "abb0717a39762106b1c4ac36cfd7de88ff4bc87dd004927f64c9e5532169ff01",
        ])
        self.samples = list(map(json.loads, rows[:3]))
        self.prior, self.trial = json.loads(rows[-1])
        ref = previous.DATA/"slurm.json.gz"
        self.assertEqual(sha(ref), "954d3d4a1eb301a887777681214f5b10f16969d0ed6c10abbef6a944d7578e14")
        self.references = list(map(json.loads, gzip.decompress(ref.read_bytes()).splitlines()[:3]))

    def check_mesh(self, old, new):
        self.assertEqual(old["shape"], new["shape"])
        self.assertEqual(old["source"], previous.SOURCE)
        self.assertEqual(new["source"], SOURCE)
        self.assertEqual(old["binary"], "cea334fc3986cd69412ddc7d7f17b6f51e8fc660702f7e0dbb991719ae54ad90")
        self.assertEqual(new["binary"], "1932a936c24576ca934a506030b8ef13702fc1a5a7dd0a4d2bd1071c6c72c822")
        for doc, name in ((old, "flux_moments"), (new, "clip_review")):
            self.assertEqual(doc["nodes"], 2)
            self.assertEqual(doc["affinity"],
                             "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de")
            self.assertEqual(sha(HERE/(name+".py")), doc["audit"])
            self.assertEqual(sha(HERE/(name+".sh")), doc["script"])
        before = flux_moments.verify(old)
        after = clip_review.verify(new)
        for key in ("paired", "polygons", "tensors"):
            self.assertEqual(old[key], new[key])
        self.assertEqual(before[:2], after[:2])
        self.assertEqual(before[3], after[3])
        self.assertLess(after[2], before[2])
        cells = new["shape"][1]**3
        owned = [r[0] for r in new["ranks"]]
        clips = [r[0] for r in new["paired"]]
        former, routed = review_rows.verify(cells, owned, clips, new["reviews"])
        for a, b, x, y in zip(old["ranks"], new["ranks"], former, routed, strict=True):
            self.assertEqual(a[:6], b[:6])
            self.assertEqual(a[7], b[7])
            self.assertEqual(a[6]-b[6], x-y, "unexplained traffic")

    def test_mesh_samples(self):
        jobs = [(5253, 5275), (5254, 5277), (5255, 5278)]
        for old, new, pair in zip(self.references, self.samples, jobs, strict=True):
            self.assertEqual((old["job"], new["job"]), pair)
            self.check_mesh(old, new)

    def test_reviewer_tie(self):
        # The equal 128-cell cuts select rank zero for the first tile.
        rows = self.samples[1]["reviews"]
        rows[0], rows[2] = rows[2], rows[0]
        with self.assertRaisesRegex(ValueError, "single tile reviewer"):
            clip_review.verify(self.samples[1])

    def test_missing_proof(self):
        self.samples[1]["reviews"][1][3] -= 1
        with self.assertRaisesRegex(ValueError, "review deliveries"):
            clip_review.verify(self.samples[1])

    def test_idle_receipt(self):
        self.samples[0]["reviews"][-1][4] += 1
        with self.assertRaisesRegex(ValueError, "review receipts"):
            clip_review.verify(self.samples[0])

    def test_missing_review_bytes(self):
        self.samples[2]["reviews"][1][5] -= 1
        with self.assertRaisesRegex(ValueError, "review byte charge"):
            clip_review.verify(self.samples[2])

    def test_unreported_traffic(self):
        self.samples[2]["ranks"][0][6] += 1
        with self.assertRaisesRegex(AssertionError, "unexplained traffic"):
            self.check_mesh(self.references[2], self.samples[2])

    def test_tensor_on_idle_rank(self):
        self.samples[0]["tensors"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "moment residency"):
            clip_review.verify(self.samples[0])

    def test_missing_delivery(self):
        self.samples[2]["tensors"][0][1] -= 1
        with self.assertRaisesRegex(ValueError, "moment deliveries"):
            clip_review.verify(self.samples[2])

    def test_mixed_gas(self):
        old, new = self.prior, self.trial
        self.assertEqual(old["binary"], "e68c39398070b379bf4a76b23b6f8856dd4c6e230e7b24a228c1e0833b3777bc")
        self.assertEqual(new["binary"], "3d5474f908b4e92c7c84328e2b74f278f47abe5644bf8313ed3c99fb9ddd8138")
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
        compare_checkpoints.histories(*review_rows.compare(old, new))

        def unpack(doc, label):
            raw = gzip.decompress((DATA/"slurm"/(label+".bin.gz")).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), doc["checkpoint"])
            return raw
        self.assertEqual(compare_checkpoints.compare(
            unpack(old, "prior"), unpack(new, "trial"), old["binary"], new["binary"]), 11214)

    def test_matched_gas_placements(self):
        # Four paired repeats. Alternate which binary goes first, keeping
        # the same cores, global cut and thread count within each job.
        for nodes, job, archive_hash, manifest in (
                (1, 5280, "39be0549b6adf39318ea574dd1477675fe23e91047316f22990f865569f273fc", "bb02f5a47c8a9e183e308b71fd30b27725bbb7c43f68ebc132478b0ab468eb14"),
                (2, 5281, "1c3c767c967ae76170e2b2fd1a36a621ccb257ec5afb62f48384d8c228c1a16c", "d61a56b7f319940f03a2853846579bd4582b5af8765cae6f40dbb9009171f1dc")):
            path = DATA/"slurm"/f"timing-{job}.txt.gz"
            self.assertEqual(sha(path), archive_hash)
            lines = gzip.decompress(path.read_bytes()).splitlines(keepends=True)
            self.assertEqual(len(lines), 28)
            def digest(raw):
                return hashlib.sha256(raw).hexdigest()
            self.assertEqual(digest(b"".join(lines[8:])), manifest)
            pins = {k: v for v, k in (s.decode().split() for s in lines[8:])}
            self.assertEqual(len(pins), 20)
            binds = None
            for i, order in enumerate(("prior trial", "trial prior", "trial prior", "prior trial")):
                prefix = f"timing-{job}/{i+1}/"
                label, row = lines[2*i:2*i+2]
                self.assertEqual(digest(label), pins[prefix+"order"])
                self.assertEqual(label.decode().strip(), order)
                self.assertEqual(digest(row), pins[prefix+"record.json"])
                pair = json.loads(row)
                for doc, ref, name in zip(pair, (self.prior, self.trial), ("prior", "trial"), strict=True):
                    self.assertEqual(doc["binary"], ref["binary"])
                    self.assertEqual(doc["checkpoint"], ref["checkpoint"])
                    self.assertEqual(doc["checkpoint"], pins[prefix+name+"/checkpoint"])
                    placement = [(r["node"], r["cpus"]) for r in doc["ranks"]]
                    if binds is None:
                        binds = placement
                    self.assertEqual(placement, binds)
                    self.assertEqual([n for n, _ in binds], [j*nodes//4 for j in range(4)])
                    self.assertTrue(all(len(cpus) == 2 for _, cpus in binds))
                    self.assertEqual(len({(n, c) for n, cpus in binds for c in cpus}), 8)
                    for scheduled, original in zip(doc["ranks"], ref["ranks"], strict=True):
                        self.assertEqual(scheduled["trace"], original["trace"])
                        self.assertEqual(self.untimed(scheduled), self.untimed(original))
                compare_checkpoints.histories(*review_rows.compare(*pair))

    def untimed(self, rank):
        rows = []
        for line in rank["diagnostics"]:
            fields = line.split()
            if fields[0] == "COST":
                self.assertEqual(len(fields), 6)
                self.assertTrue(0 < float(fields[2]) < float("inf") and int(fields[3]) > 0)
                fields = fields[:2]+fields[4:]
            elif fields[0] == "WINDOW":
                self.assertEqual(len(fields), 12)
                self.assertTrue(all(0 <= float(v) < float("inf") for v in fields[9:]))
                fields = fields[:9]
            elif fields[0] == "SWEEPS":
                self.assertEqual(len(fields), 7)
                self.assertGreaterEqual(int(fields[-1]), 0)
                fields = fields[:-1]
            rows.append(fields)
        return rows

    def test_idle_import(self):
        self.samples[0]["paired"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "idle receiver"):
            clip_review.verify(self.samples[0])

    def test_duplicate_producer(self):
        self.samples[2]["paired"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "publication coverage"):
            clip_review.verify(self.samples[2])


if __name__ == "__main__":
    unittest.main()
