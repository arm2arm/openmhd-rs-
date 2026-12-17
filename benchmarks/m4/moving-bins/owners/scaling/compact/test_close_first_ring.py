"""Cross-check first-ring replay against the preceding full-key MPICH build."""
from collections import Counter
from copy import deepcopy
import math
import struct
import gzip
import json
from pathlib import Path
import unittest

from close_archive import Archive, OwnerComparison, ROOT, rows, sha
from first_ring_rows import audit, slurm_table, tables, trials
import test_close_separation as baseline
import compare_checkpoints as images
from stencil_open import cost, entries

OPEN_MPI = "e27aaaf34344fe9d7bf6a573bf127a72bda2adaec9cf9fe660203c8a95e5cc51"
SOURCE = "ec8e52269909a6a4b43df0a44ddbdb0c919c14b7"
BINARY = "961b53ed7f903877f0b9bece90324c4709ab3fe3a52039d3ea94d0f57cd0405b"
FAULT = "7c621ae6995955e75689422145eb2baa75e0f70e12ae6bdd5e483709c1f34cac"
RUNNER = "21d728cce150e37a3c8ada8f42e11278d5ef49a72b8f3cf8adc9affc277ce149"
ARCHIVE = "483ebc0889517bed4d3a25ce2f9116f4e3c868e77b1a498713620c3858851c06"
TIMINGS = "375e244d13b9db22401c922c70b16b2cafaf78f9f238c8a47de528ef150d394f"
PAIR = "c3e306582ea24917c43cbe4a3d45b1bf4a9fe700a5f095ebfc77945a052f41c3"
DATA = ROOT / "m3_first_ring_keys" / SOURCE[:10]


class FirstRing(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "ring_case.py.txt"
    fault_binary = FAULT

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        raw = gzip.decompress((DATA / "timings.json.gz").read_bytes())
        if sha(raw) != TIMINGS:
            raise ValueError("unrecognized timing receipts")
        cls.pairs = json.loads(raw)

    @classmethod
    def measure(cls):
        return trials(cls.pairs, cls.cases, RUNNER, PAIR)

    def test_paired_storage_work_and_timings(self):
        self.assertEqual(sha((DATA / "time_pair.py.txt").read_bytes()), PAIR)
        self.assertEqual(len({p["receipt"] for p in self.pairs}), 6)
        for record in self.pairs:
            for field in ("workflow", "receipt"):
                self.assertRegex(record[field], "^[0-9a-f]{64}$")
        report = Path(__file__).with_name("FIRST_RING_KEYS.md").read_text(encoding="utf-8")
        self.assertEqual([s for s in report.splitlines() if s.startswith("| ")],
                         list(tables(self.cases, self.measure())) + list(slurm_table(DATA)))

    def test_slurm_layouts(self):
        # The Slurm records contain numerical node ordinals and CPU affinity.
        raw = gzip.decompress((DATA / "slurm.json.gz").read_bytes())
        self.assertEqual(sha(raw), "a444f066270c30d1ae139db09d97c2a21ec19a0c9a6adf8d7fd6633d0a67802a")
        docs = json.loads(raw)
        layouts = {"serial": ("serial", 1, 1), "one": ("trial", 1, 8),
                   "two": ("trial", 2, 8), "prior": ("prior", 2, 8),
                   "all96": ("trial", 2, 96)}
        self.assertEqual(set(docs), set(layouts))
        runner = sha((DATA / "slurm_case.py.txt").read_bytes())
        self.assertEqual(runner, "28915d3cfe9b2cbb61287aca430fb735079ed1e8a49f6f7cd419cffcde894d0c")
        native = gzip.decompress((DATA / "openmpi.bin.gz").read_bytes())
        reference = rows(docs["serial"]["ranks"][0], "trace", "TICK")
        self.assertEqual(len(reference), 16)
        reana = rows(self.cases["serial-n8-r1-t1"]["ranks"][0], "trace", "TICK")
        for a, b in zip(reference, reana, strict=True):
            self.assertEqual(a[8:16], b[8:16])
            self.assertEqual(a[17], b[17])
            for i, bound in [(16, 1e-12), (18, 1e-9)]:
                self.assertTrue(0 <= float(a[i]) <= bound)
        for label, (mode, nodes, count) in layouts.items():
            doc = docs[label]
            self.assertEqual((doc["source"], doc["runner"], doc["binary"]),
                             (SOURCE, runner, OPEN_MPI))
            self.assertEqual((doc["mode"], doc["workers"], doc["nodes"], len(doc["ranks"])),
                             (mode, 1, nodes, count))
            self.assertEqual(doc["checkpoint"], sha(native))
            self.assertTrue(0 < doc["seconds"] < math.inf)
            placement = {(d["node"], d["core"]) for d in doc["ranks"]}
            self.assertEqual(len(placement), count)
            self.assertEqual(Counter(n for n, _ in placement),
                             {node: count//nodes for node in range(nodes)})
            received = 0
            for i, rank in enumerate(doc["ranks"]):
                with self.subTest(case=label, rank=i):
                    actual = rows(rank, "trace", "TICK")
                    self.assertEqual(actual[-1][-1], doc["checkpoint"])
                    for t, (a, b) in enumerate(zip(actual, reference, strict=True), 1):
                        self.assertEqual(a[:3], ["TICK", str(i), str(t)])
                        self.assertEqual(a[8:], b[8:])
                    if mode == "serial":
                        continue
                    diag = rank["diagnostics"]
                    received += cost(diag, i)
                    steps = range(1, 17)
                    faces = entries(diag, "PLANES", i, steps)
                    for tag, ticks in [("FITSETUP", steps), ("OPENSETUP", [5, 9, 13])]:
                        setup = entries(diag, tag, i, ticks)
                        for t in ticks:
                            direct = 2*faces[t][0]
                            self.assertEqual(direct, 8122)
                            keys = [41450, 124350, direct] if mode == "prior" else [direct, 3*direct, 0]
                            self.assertEqual(setup[t][-3:], keys)
            if count == 8:
                self.assertEqual(received, 297277980)
            if count == 96:
                self.assertEqual(received, 2290228908)

    def test_slurm_platform_difference(self):
        native = gzip.decompress((DATA / "openmpi.bin.gz").read_bytes())
        path = ROOT / "m3_owner_gas_close/a6d0bba949/slurm/5652/checkpoint.bin.gz"
        earlier = gzip.decompress(path.read_bytes())
        self.assertEqual(sha(earlier), "d67e80d9789289fafb394123fd28d63836185f1130bd49daf3f2fe4610727e11")
        binary = "52e1d866165424d23564d9c4907834a234e42068748c8dc038c01e2ef3bbcd2a"
        self.assertEqual(images.compare(earlier, native, binary, OPEN_MPI), 86478)
        # Compare the same ordered byte differences recorded by test_close_matrix.
        other = self.current.native(self.cases["serial-n8-r1-t1"])
        a = b"".join(images.survey(other, BINARY))
        b = b"".join(images.survey(native, OPEN_MPI))
        changes = [struct.pack("<QBB", i, x, y)
                   for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
        self.assertEqual(len(changes), 2113)
        self.assertEqual(sha(b"".join(changes)),
                         "db8867b7318a2891d38ec1ea71c6d992ba65093edb7a3c6c5400259a5b2dc3fa")

        def cells(raw):
            end = 40 + images.word(raw, 32) - 72
            start = end - 160*512
            self.assertEqual(images.word(raw, end), 32)
            self.assertEqual(images.word(raw, start-8), 512)
            return struct.iter_unpack("<QQ3d3q12d", raw[start:end])

        for x, y in zip(cells(native), cells(other), strict=True):
            self.assertEqual(x[:8], y[:8])  # ID, position and winding
            self.assertEqual(x[11:16], y[11:16])  # conserved gas
            for start, end, limit in [(8, 11, 4.17e-17), (16, 19, 5.80e-24), (19, 20, 1.09e-30)]:
                self.assertLessEqual(max(abs(x[i]-y[i]) for i in range(start, end)), limit)

    def test_rejected_serial_replay_is_retained(self):
        record = self.current.load()["failed_replay"]
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["case"]["source"], "02875e2dd10d8d5d703686ab2c4640dfe3afcd2e")
        self.assertEqual(record["case"]["runner"], RUNNER)
        self.assertEqual(record["case"]["mode"], "restart")
        self.assertNotEqual(record["case"]["binary"], BINARY)
        self.assertNotEqual(record["workflow"], self.cases["restart-n4-r4-t2"]["workflow"])
        self.assertEqual(record["observed_errors"], ["rank 2: wrong operator setup coverage"])
        self.assertEqual(record["observed_operators"], ["ADJACENCY 2 1 62 1038 1038 16 0"])
        for field in ("job_log", "spec", "workflow"):
            self.assertRegex(record[field], "^[0-9a-f]{64}$")

    def test_pending_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        for label in ("prefix-n4-r2-t1", "restart-n4-r4-t2"):
            audit(self.earlier[label], self.cases[label], resumed=True)
        name = "fault-n4-r4-t1"
        self.assertEqual(self.cases[name]["faults"], self.earlier[name]["faults"])
        self.assertEqual([len(x) for x in self.cases[name]["faults"]], [12]*4)

    def test_reject_incomplete_or_stale_inventory(self):
        before = self.cases["prior-n4-r3-t2"]
        trial = self.cases["trial-n4-r3-t2"]
        for tag, col, reason in [
                ("FITSETUP 0 2", 7, "changed setup"),
                ("FITSETUP 0 6", 9, "first ring coverage"),
                ("FITSETUP 0 6", 10, "first ring coverage"),
                ("FITSETUP 0 6", 11, "first ring coverage"),
                ("OPENSETUP 0 5", 3, "changed setup"),
                ("OPENSETUP 0 9", 10, "first ring coverage"),
                ("OPENSETUP 0 13", 11, "first ring coverage"),
                ("COST 0", -1, "receive total")]:
            with self.subTest(tag=tag, column=col):
                changed = deepcopy(trial)
                log = changed["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(log) if s.startswith(tag+" "))
                fields = log[j].split()
                fields[col] = str(int(fields[col])+1)
                log[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, reason):
                    audit(before, changed)
        for duplicate in (True, False):
            changed = deepcopy(trial)
            log = changed["ranks"][0]["diagnostics"]
            row = next(s for s in log if s.startswith("FITSETUP 0 8 "))
            if duplicate:
                log.append(row)
            else:
                log.remove(row)
            with self.assertRaisesRegex(ValueError, "FITSETUP clock"):
                audit(before, changed)
        changed = deepcopy(trial)
        trace = changed["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(trace) if s.startswith("TICK 0 2 "))
        trace[j] = trace[j][:-1] + ("1" if trace[j][-1] == "0" else "0")
        with self.assertRaisesRegex(ValueError, "intermediate checkpoint"):
            audit(before, changed)

    def test_reject_incomparable_timing(self):
        for label in ("workflow", "order", "binary", "case", "clock", "wall"):
            pairs = deepcopy(self.pairs)
            p = pairs[0]
            current = p["results"]["trial"]
            if label == "order":
                p["spec"]["order"].reverse()
            elif label == "workflow":
                p["workflow"] = pairs[1]["workflow"]
            elif label == "binary":
                current["case"]["binary"] = baseline.BINARY
            elif label == "case":
                p["spec"]["cases"]["prior"]["mode"] = "trial"
            elif label == "clock":
                current["ranks"][0]["trace"].pop()
            elif label == "wall":
                current["seconds"] = float("inf")
            with self.subTest(case=label), self.assertRaises(ValueError):
                trials(pairs, self.cases, RUNNER, PAIR)


if __name__ == "__main__":
    unittest.main()
