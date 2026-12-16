"""Check synchronized owner gas, clocks, migration and restart."""
import gzip
import json
import math
import unittest

import compare_checkpoints as images
from owner_gas_close import audit
from compact_run import sha
import plane_rows
import test_writer_rates as previous
from test_stencil_open import digest

SOURCE = "a6d0bba9495cc3c6ac67155e70bbdc5e401425b0"
DATA = previous.DATA.parents[1] / "m3_owner_gas_close" / SOURCE[:10]
SLURM_BINARY = "52e1d866165424d23564d9c4907834a234e42068748c8dc038c01e2ef3bbcd2a"


class SlurmGas(unittest.TestCase):
    def test_rejection_and_retry_over_migration(self):
        root = DATA / "slurm/5647"
        manifest = root / "verified.sha256"
        self.assertEqual(sha(manifest), "5cf0b398205758af5258b608b4fac5c9ba01b08a3a8c8e60911a3c01122ef5fd")
        lines = []
        for rank, (old, new) in enumerate([(165, 206), (166, 204), (196, 191), (282, 199)]):
            p = root / f"rank-{rank}.txt"
            lines.append(f"{sha(p)}  fault-5647/{p.name}")
            self.assertEqual(p.read_text().splitlines(), [
                f"COLUMNFAULTS {rank} order clock value missing retry",
                f"STENCILFAULTS {rank} gas potential limit rank flow retry {old} {new} 20 537",
                f"GASFAULTS {rank} value echo digest rollback retry",
                f"WRITERFAULTS {rank} order tick value missing clock rollback retry",
                f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"])
        self.assertEqual(lines, manifest.read_text().splitlines())

    def check_run(self, job, nodes, side, baseline, manifest_hash):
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
        base = previous.DATA / "slurm" / str(baseline) / "checkpoint.bin.gz"
        older = gzip.decompress(base.read_bytes())
        count = images.compare(older, native, previous.SLURM_BINARY, SLURM_BINARY)
        self.assertEqual(count, 11214 if side == 4 else 86478)
        archive = json.loads(gzip.decompress((base.parent / "record.json.gz").read_bytes()))
        baseline_run = archive[0]["records"][1]
        self.assertEqual(baseline_run["binary"], previous.SLURM_BINARY)
        self.assertEqual(baseline_run["checkpoint"], digest(older))
        runs = json.loads(raw)
        self.assertEqual([r["first"] for r in runs],
                         ["prior", "trial", "trial", "prior"] if side == 4 else ["prior", "trial"])
        reference, cores, traffic = None, None, None
        dt = 2.**(-23 if side == 4 else -27)
        for run in runs:
            prior, trial = run["records"]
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
            self.assertEqual([r["trace"] for r in prior["ranks"]],
                             [r["trace"] for r in trial["ranks"]])
            left, right, counts = audit(prior, trial, cells=side**3)
            self.assertTrue(all(n > 0 for n in counts))
            # Compare every rank at every close with the recorded row counts.
            small = [(12, 64, 64), (12, 64, 64), (16, 64, 64), (24, 64, 64)]
            wide = [(96, 491, 494), (96, 474, 478), (128, 478, 484), (192, 497, 501)]
            layout = small if side == 4 else wide
            cells = side**3
            for i, (own, gas, union) in enumerate(layout):
                lines = trial["ranks"][i]["diagnostics"]
                self.assertEqual([s for s in lines if s.startswith("CLOSEGAS ")], [
                    f"CLOSEGAS {i} {t} {cells} {own} {gas} {cells//4} {union} {own}"
                    for t in (4, 8, 12, 16)])
                # Each union intersects every producer, requiring all peer receipts.
                self.assertGreater(union, cells-min(w for w, _, _ in layout))
            if traffic is None:
                traffic = counts
            self.assertEqual(traffic, counts)
            images.histories(dict(plane_rows.without_timing(left), case=side),
                             dict(plane_rows.without_timing(right), case=side))
        left, right, counts = audit(baseline_run, runs[0]["records"][1], cells=side**3)
        self.assertEqual(traffic, counts)
        images.histories(dict(plane_rows.without_timing(left), case=side),
                         dict(plane_rows.without_timing(right), case=side))
        return key, reference, traffic

    def test_wrong_ownership_clock_payload_and_work(self):
        path = DATA / "slurm/5650/record.json.gz"
        rows = json.loads(gzip.decompress(path.read_bytes()))[0]["records"]
        before, after = rows
        for rank, tag, column, why in [
                (0, "CLOSEGAS 0 4", 3, "wrong producer cut"),
                (0, "CLOSEGAS 0 4", 4, "wrong producer cut"),
                (1, "CLOSEGAS 1 4", 5, "gas subscriptions"),
                (1, "CLOSEGAS 1 4", 6, "review interval"),
                (0, "CLOSEGAS 0 8", 7, "gas subscriptions"),
                (1, "CLOSEGAS 1 8", 8, "native rows"),
                (1, "WRITERRATES 1 8", 7, "writer rates"),
                (1, "OPENROWS 1 5", 5, "opening rows"),
                (1, "ACCEPTED 1 4", 4, "accepted cut"),
                (1, "ROUTE 1 5", -1, "route or output changed"),
                (1, "ROUTE 1 5", -2, "step receive delta"),
                (1, "ROUTE 1 8", -2, "step receive delta"),
                (1, "COST 1", -2, "work count"),
                (1, "COST 1", -1, "total receive delta")]:
            with self.subTest(tag=tag, column=column):
                lines = after["ranks"][rank]["diagnostics"]
                j = next(i for i, s in enumerate(lines) if s.startswith(tag + " "))
                line = lines[j]
                words = line.split()
                words[column] = str(int(words[column])+1)
                lines[j] = " ".join(words)
                with self.assertRaisesRegex(ValueError, why):
                    audit(before, after)
                lines[j] = line
        lines = after["ranks"][0]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("CLOSEGAS 0 8 ")))
        with self.assertRaisesRegex(ValueError, "CLOSEGAS clock"):
            audit(before, after)

    def test_placements_and_repetitions(self):
        observations = {}
        for case in [
                (5650, 1, 4, 5606, "55c796ed09738938a8e7709cd9e2140ac6d9621a480e6db3b5a8d85fab687fc6"),
                (5651, 2, 4, 5607, "3eb3344db3b7233c77b07f66eb52d5503503dd453c9f36916ec17bd1752cc0e0"),
                (5652, 1, 8, 5613, "ea6feaafbfd950f00d406633db68b722970aa7fc37c1ba14af6b33424c61a3fa"),
                (5653, 2, 8, 5614, "8961cd9902f548685ce7d4514c9d2324f18c90cbb470026ec59be496be7e12d8")]:
            with self.subTest(job=case[0]):
                result = self.check_run(*case)
                self.assertEqual(result, observations.setdefault(case[2], result))
        self.assertEqual(set(observations), {4, 8})
        self.assertEqual(observations[4][2], [30720, 43008, 72528])
        self.assertEqual(observations[8][2], [245760, 323680, 72528])


if __name__ == "__main__":
    unittest.main()
