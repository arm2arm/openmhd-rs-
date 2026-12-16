"""Compare distributed mixed openings with the global parent path."""
import gzip
import hashlib
import json
import math
import struct
import unittest

import compare_checkpoints as images
from compact_run import require, sha
import plane_rows
from stencil_open import audit
import test_owner_parent as previous
from test_opening_support import compare_builds

SOURCE = "524fee08407d6afa74efe5290f5227f9acd85c56"
BINARY = "290dda7fe4043cbb6614aa3d5bc990ee3a175f7dcb727dab2d8b9b3673a79db3"
RUNNER = "24d9d5e98ba1ac95927a7d57fccf8403ce374c7a1f48e7d3957cfbc4592eb156"
DATA = previous.DATA.parents[1] / "m3_stencil_open" / SOURCE[:10]
OLD_SLURM = "83d60d93742b007082ba38df83dd899704ae6542e8b2c76d3d8c677b0c8136f9"
SLURM_BINARY = "4db62c27f0545f244eb82edcf6dc29882212574f8f21f97d726b73693fb3be8a"


def reopen(old, new):
    require(set(old) == set(new), "missing case")
    left, right = {}, {}
    for key in old:
        a, b = old[key], new[key]
        if key.startswith(("trial-n4-", "restart-n4-")):
            offset = 2 if key.startswith("restart") else 0
            a, b, halo = audit(a, b, 64, offset, 16-offset)
            require(all(row[2:4] == [64, 64] for r in halo for row in r.values()),
                    "irregular 4^3 stencil")
        left[key] = plane_rows.without_timing(a)
        right[key] = plane_rows.without_timing(b)
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class StencilOpening(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "1bb5e2573fc39229c1c04916bbcc73244d511c70f3ed27904a4ec2f15f32c21b")
        self.assertEqual(sha(new), "d38d140cf0aebe21a57639c55da9044991b56571ad795a8325d0e10f671846a2")
        self.assertEqual(sha(DATA / "stencil_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        reopen(self.old, self.new)

    def test_resume_reopens_after_two_ticks(self):
        key = "restart-n4-r4-t2"
        rows = self.new[key]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("OPENROWS 0 3 ")))
        with self.assertRaisesRegex(ValueError, "OPENROWS clock"):
            audit(self.old[key], self.new[key], 64, 2, 14)

    def test_corrupted_records(self):
        key = "trial-n4-r3-t2"
        rows = self.new[key]["ranks"][1]["diagnostics"]
        for tag, column, why in [
                ("OPENROWS 1 5", 4, "subscription inventory"),
                ("OPENROWS 1 5", 5, "subscription inventory"),
                ("OPENROWS 1 5", 7, "clock bytes"),
                ("BACKUP 1 6", 4, "rollback moved"),
                ("PAIRING 1 4", 3, "closing producer"),
                ("WINDOW 1 5", 3, "prediction placement"),
                ("LLOYD 1 5", 3, "Lloyd local work"),
                ("ROUTE 1 5", -1, "route or output changed"),
                ("ROUTE 1 5", -2, "unexplained receive delta"),
                ("ROUTE 1 6", -2, "traffic outside reopening"),
                ("COST 1", -1, "unexplained receive delta")]:
            with self.subTest(tag=tag, column=column):
                j = next(i for i, s in enumerate(rows) if s.startswith(tag + " "))
                before = rows[j]
                words = before.split()
                words[column] = str(int(words[column])+1)
                rows[j] = " ".join(words)
                with self.assertRaisesRegex(ValueError, why):
                    audit(self.old[key], self.new[key], 64)
                rows[j] = before

    def test_extra_opening_on_prescribed_wave(self):
        key = "trial-n8-r4-t2"
        self.new[key]["ranks"][0]["diagnostics"].append("OPENROWS 0 5 512 128 500 512 3408")
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            reopen(self.old, self.new)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class SlurmOpening(unittest.TestCase):
    def test_rejection_and_retry_over_migration(self):
        root = DATA / "slurm/5552"
        manifest = root / "verified.sha256"
        self.assertEqual(sha(manifest), "e95f1ffb03b294dbd2d1d3c934816167ac17521e5ac15f541493b0cc8e655f8a")
        lines = []
        for rank, (old, new) in enumerate([(165, 206), (166, 204), (196, 191), (282, 199)]):
            p = root / f"rank-{rank}.txt"
            lines.append(f"{sha(p)}  fault-5552/{p.name}")
            self.assertEqual(p.read_text().splitlines(), [
                f"STENCILFAULTS {rank} gas potential limit rank flow retry {old} {new} 20 537",
                f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"])
        self.assertEqual(lines, manifest.read_text().splitlines())

    def check_run(self, job, nodes, side, manifest_hash):
        root = DATA / "slurm" / str(job)
        manifest = root / "verified.sha256"
        self.assertEqual(sha(manifest), manifest_hash)
        raw = gzip.decompress((root / "record.json.gz").read_bytes())
        native = gzip.decompress((root / "checkpoint.bin.gz").read_bytes())
        key = digest(native)
        self.assertEqual(manifest.read_text().splitlines(), [
            f"{digest(raw)}  linked-{job}/record.json",
            f"{key}  linked-{job}/trial/checkpoint",
            f"{key}  linked-{job}/prior/checkpoint"])
        images.survey(native, SLURM_BINARY)
        prior, trial = json.loads(raw)
        reference, cores = None, None
        dt = 2.**(-23 if side == 4 else -27)
        for doc, version in [(prior, "prior"), (trial, "trial")]:
            self.assertEqual((doc["version"], doc["side"], doc["binary"], doc["checkpoint"]),
                             (version, side, SLURM_BINARY, key))
            self.assertEqual(len(doc["ranks"]), 4)
            slots = [(r["node"], c) for r in doc["ranks"] for c in r["cpus"]]
            self.assertEqual(len(set(slots)), 8)
            self.assertEqual(sorted(n for n, _ in slots),
                             [i for i in range(nodes) for _ in range(8//nodes)])
            if cores is None:
                cores = slots
            self.assertEqual(cores, slots)
            for i, rank in enumerate(doc["ranks"]):
                self.assertEqual(len(rank["cpus"]), 2)
                trace = [s.split() for s in rank["trace"]]
                self.assertEqual(len(trace), 16)
                for t, row in enumerate(trace, 1):
                    self.assertEqual(len(row), 20)
                    self.assertEqual(row[:3], ["TICK", str(i), str(t)])
                    self.assertEqual(float(row[8]), t*dt)
                    self.assertTrue(all(math.isfinite(float(z)) for z in row[8:-1]))
                    self.assertGreater(min(map(float, row[14:16])), 0)
                    for value, bound in zip(row[16:19], (1e-12, 1e-10, 1e-9), strict=True):
                        self.assertTrue(0 <= float(value) <= bound)
                self.assertEqual(trace[-1][-1], key)
                clocks = [row[8:] for row in trace]
                if reference is None:
                    reference = clocks
                self.assertEqual(reference, clocks)
        left, right, halo = audit(prior, trial, side**3)
        images.histories(dict(plane_rows.without_timing(left), case=side),
                         dict(plane_rows.without_timing(right), case=side))
        if side == 4:
            base = gzip.decompress((previous.DATA / "slurm/checkpoint.bin.gz").read_bytes())
            self.assertEqual(digest(base), "a2252530243aa79e45dfacb10649ec20b8cdd27edd53cdf51261be32e18013a3")
            self.assertEqual(images.compare(base, native, OLD_SLURM, SLURM_BINARY), 11214)
        return key, reference, halo

    def test_platform_difference_is_unchanged(self):
        # The earlier build already differed across installations. Preserve
        # the complete ordered (offset, MPICH byte, Slurm byte) sequence,
        # in addition to requiring byte equality within each installation.
        def differences(root, folder, binary, driver):
            archive = json.loads(gzip.decompress((root / "reana.json.gz").read_bytes()))
            key = archive["trial-n4-r4-t2"]["checkpoint"]
            remote = gzip.decompress((root / (key+".bin.gz")).read_bytes())
            local = gzip.decompress((root / "slurm" / folder / "checkpoint.bin.gz").read_bytes())
            self.assertEqual(digest(remote), key)
            a = b"".join(images.survey(remote, binary))
            b = b"".join(images.survey(local, driver))
            self.assertEqual((len(a), len(b)), (11214, 11214))
            # The 4^3 gas parent ends with 64 records, a length-prefixed
            # 32-byte witness and a 32-byte seal. Check all 20 fields in
            # each record, including the conserved state and windings.
            def rows(raw):
                end = 40 + images.word(raw, 32) - 72
                self.assertEqual(images.word(raw, end), 32)
                self.assertEqual(images.word(raw, end-64*160-8), 64)
                return struct.iter_unpack("<QQ3d3q12d", raw[end-64*160:end])

            values = list(zip(rows(remote), rows(local), strict=True))
            self.assertEqual(len(values), 64)
            for x, y in values:
                self.assertEqual(x[:8], y[:8])
                self.assertEqual(x[11:16], y[11:16])
            for columns, maximum in [(range(8, 11), 4.163336342344337e-17),
                                     (range(16, 19), 1.7205356741102976e-22),
                                     ([19], 1.0097419586828951e-28)]:
                self.assertEqual(max(abs(x[i]-y[i]) for x, y in values for i in columns), maximum)
            return [(i, u, v) for i, (u, v) in enumerate(zip(a, b, strict=True)) if u != v]

        original = differences(previous.DATA, "", previous.BINARY, OLD_SLURM)
        self.assertEqual(len(original), 310)
        for job in ("5553", "5555"):
            self.assertEqual(differences(DATA, job, BINARY, SLURM_BINARY), original)

    def test_placements_and_subscriptions(self):
        observations = {}
        for job, nodes, side, manifest_hash in [
                (5553, 1, 4, "16a81944b5810319a0078eccf7268fbb66ee9ec2dc15220f0c48c38820bfa08a"),
                (5555, 2, 4, "0bc0a19a35f62f65f141dbf0997753cd107dc96f567a6119f453a7c0f79b1609"),
                (5554, 1, 8, "cd2028c3d4b379f5b90be8e27c6061744aeee5eecd41763d8e0cdb91d07cdfa6"),
                (5556, 2, 8, "9b2c41a2a478c1e36fd8613efed5ac39713fcc251c42311b2d57e38897426ff4")]:
            with self.subTest(job=job):
                record = self.check_run(job, nodes, side, manifest_hash)
                self.assertEqual(record, observations.setdefault(side, record))
                _, _, halos = record
                for rows in halos:
                    for _, _, gas, magnetic, _ in rows.values():
                        self.assertEqual(magnetic, side**3)
                        if side == 4:
                            self.assertEqual(gas, 64)
                        else:
                            self.assertLess(gas, 512)


if __name__ == "__main__":
    unittest.main()
