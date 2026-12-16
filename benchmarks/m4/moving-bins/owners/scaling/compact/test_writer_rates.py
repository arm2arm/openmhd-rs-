"""Check synchronized magnetic rates, clocks, migration and restart."""
import gzip
import json
import math
import unittest

import compare_checkpoints as images
from writer_rates import audit
from compact_run import sha
import plane_rows
import test_compact_columns as previous
from test_stencil_open import digest

SOURCE = "2b6256aac70f465bbb387dccaceadc1826c1a4a2"
DATA = previous.DATA.parents[1] / "m3_writer_rates" / SOURCE[:10]
SLURM_BINARY = "5e334b4ac4b9db50f26608bbf0c4c950f3b14f83faf4cb954c36ff93ce1ebaed"


class SlurmRates(unittest.TestCase):
    def test_rejection_and_retry_over_migration(self):
        root = DATA / "slurm/5602"
        manifest = root / "verified.sha256"
        self.assertEqual(sha(manifest), "1b7b12705975a229d213c0e798e502bdefbe8c11193e841644f95d2978466e21")
        lines = []
        for rank, (old, new) in enumerate([(165, 206), (166, 204), (196, 191), (282, 199)]):
            p = root / f"rank-{rank}.txt"
            lines.append(f"{sha(p)}  fault-5602/{p.name}")
            self.assertEqual(p.read_text().splitlines(), [
                f"COLUMNFAULTS {rank} order clock value missing retry",
                f"STENCILFAULTS {rank} gas potential limit rank flow retry {old} {new} 20 537",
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
        reference, cores, savings = None, None, None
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
            left, right, saved = audit(prior, trial, cells=side**3)
            self.assertTrue(saved[0] > saved[1]+saved[2] > 0)
            if savings is None:
                savings = saved
            self.assertEqual(savings, saved)
            images.histories(dict(plane_rows.without_timing(left), case=side),
                             dict(plane_rows.without_timing(right), case=side))
        left, right, saved = audit(baseline_run, runs[0]["records"][1], cells=side**3)
        self.assertEqual(savings, saved)
        images.histories(dict(plane_rows.without_timing(left), case=side),
                         dict(plane_rows.without_timing(right), case=side))
        return key, reference, savings

    def test_wrong_ownership_clock_payload_and_work(self):
        path = DATA / "slurm/5606/record.json.gz"
        rows = json.loads(gzip.decompress(path.read_bytes()))[0]["records"]
        before, after = rows
        for rank, tag, column, why in [
                (0, "WRITERRATES 0 4", 3, "wrong producer cut"),
                (0, "WRITERRATES 0 4", 4, "rate replication"),
                (1, "WRITERRATES 1 4", 4, "rate replication"),
                (1, "WRITERRATES 1 4", 5, "wrong producer cut"),
                (0, "WRITERRATES 0 8", 6, "rate block coverage"),
                (1, "WRITERRATES 1 8", 6, "rate block coverage"),
                (1, "WRITERRATES 1 8", 7, "summary bytes"),
                (1, "ACCEPTED 1 4", 4, "accepted cut"),
                (1, "ROUTE 1 5", -1, "route or output changed"),
                (1, "ROUTE 1 5", -2, "step receive delta"),
                (1, "ROUTE 1 8", -2, "step receive delta"),
                (1, "COST 1", -2, "packet count"),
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
        lines.remove(next(s for s in lines if s.startswith("WRITERRATES 0 8 ")))
        with self.assertRaisesRegex(ValueError, "WRITERRATES clock"):
            audit(before, after)

    def test_placements_and_repetitions(self):
        observations = {}
        for case in [
                (5606, 1, 4, 5574, "26262707aa8cf16564a413db21cf3cf983540271a572dc3d176d788b0c47b28c"),
                (5607, 2, 4, 5575, "8abb8694cfbc5acdb106207191ac4e45e46204dffa17c5b83a7b23a013b45db8"),
                (5613, 1, 8, 5576, "096db1f1c2892b5156c41ca044fd4db6cedc0a3deea138d2e5a5c21ae1fceb2b"),
                (5614, 2, 8, 5578, "af67ace26ed7f5580122237615b15a47329b72994b03b48e20b42888b0b78cf0")]:
            with self.subTest(job=case[0]):
                result = self.check_run(*case)
                self.assertEqual(result, observations.setdefault(case[2], result))
        self.assertEqual(set(observations), {4, 8})
        self.assertEqual(observations[4][2], [166656, 10800, 14848])
        self.assertEqual(observations[8][2], [1333248, 10800, 108032])


if __name__ == "__main__":
    unittest.main()
