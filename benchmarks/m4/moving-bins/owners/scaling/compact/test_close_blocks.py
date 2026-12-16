"""Compare owner blocks with per-cell metrics and the preceding MPI build."""
from copy import deepcopy
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows, sha
from compare_checkpoints import histories
from flux_moments import check_counts
from review_rows import verify as verify_reviews
from plane_rows import without_timing
from rank_blocks import audit, recover
import test_close_flux_delivery as baseline

SOURCE = "1e9ebbd6a5f948d9b1a2e8be7fc3a20be87af487"
BINARY = "2da215d1a4092acf760da09574d0a5e6edb5492691fa0391c0e66f9ee5b10f86"
FAULT = "9a8f07d92f245fc6d8fc8f1ec84db6781c75968188ef32eb1e77cb50637d66c4"
RUNNER = "454d2f176e3e653b278b682f645a4567381d28fc6441355553a8fe6e589fa74f"
ARCHIVE = "fc6ffc4ec3a78b54a14986925be0e6b04064e0ffada37dbfe94622dc3b188ddf"
DRIFT_RUNNER = "e268b7a5429769c566bd64a4f008f034962234a0bbf8e8f521f21523c4870c0a"
DRIFT = "72271aec849868d84325670b6bc9e82daf9dbe207662ec8b21c841d68fdddba9"
DATA = ROOT / "m3_rank_drift_metrics" / SOURCE[:10]


class RankBlocks(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "block_case.py.txt"
    fault_binary = FAULT

    def test_multiple_tiles_idle_rank_and_scaled_domain(self):
        self.assertEqual(self.builds["mpi"]["drift-sites"], DRIFT)
        self.assertEqual(sha((DATA / "drift_case.py.txt").read_bytes()), DRIFT_RUNNER)
        geometry = self.current.load()["geometry"]
        self.assertEqual(set(geometry), {"blocks-n16-r8-t1", "blocks-idle-n16-r4-t2",
                                         "blocks-scaled-n4-r4-t1", "blocks-idle-n2-r4-t1"})
        docs = [*self.cases.values(), *geometry.values()]
        for key in ("workflow", "receipt"):
            self.assertEqual(len({d[key] for d in docs}), 19)
        for label, doc in geometry.items():
            case = doc["case"]
            mode, n, size = case["mode"], case["side"], case["ranks"]
            self.assertEqual(label, f"{mode}-n{n}-r{size}-t{case['workers']}")
            self.assertEqual((case["source"], case["binary"], case["runner"]),
                             (SOURCE, DRIFT, DRIFT_RUNNER))
            self.assertEqual(len(doc["ranks"]), size)
            cells = n**3
            tiles = (cells+511)//512
            made = escaped = owned = faces = 0
            totals = set()
            owners, imports, ledgers, moments, surfaces = [], [], [], [], []
            for rank, lines in enumerate(doc["ranks"]):
                *measurements, drift = [line.split() for line in lines]
                self.assertEqual([row[:2] for row in measurements], [
                    [tag, str(rank)] for tag in ("BLOCKS", "POLYGONS", "TENSORS", "REVIEWS", "PAIRED")])
                self.assertEqual(drift[:5], ["DRIFT", mode, str(n), str(case["workers"]), str(rank)])
                num, indexed, total, incident, *_ = map(int, drift[5:])
                blocks, polygons, tensors, reviews, paired = [
                    list(map(int, row[2:])) for row in measurements]
                here, other, explicit, remote = blocks
                _, _, _, local, sent, got, *_ = paired
                idle = mode == "blocks-idle" and rank == size-1
                self.assertEqual(num == 0, idle)
                self.assertEqual(here == 0, idle)
                self.assertTrue(num <= indexed <= cells and 0 <= here <= tiles)
                self.assertTrue(0 <= explicit <= local <= incident <= total)
                self.assertTrue(0 <= remote <= total-local and other > 0)
                self.assertEqual(polygons[:2], [incident, total])
                self.assertEqual(tensors[0], incident+tensors[2])
                owners.append(num)
                imports.append(paired[0])
                ledgers.append(reviews)
                moments.append(tensors)
                surfaces.append(polygons)
                self.assertEqual(sent, 192*here + 97*num + 41*local + 8*explicit)
                self.assertEqual(got, 192*other + 97*(cells-num) + 41*(total-local) + 8*remote)
                if idle:
                    self.assertEqual((indexed, incident, local, sent, tensors[0]), (0, 0, 0, 0, 0))
                made += here
                escaped += explicit
                owned += num
                faces += local
                totals.add((here+other, explicit+remote, total))
            verify_reviews(cells, owners, imports, ledgers)
            check_counts(moments, surfaces, size)
            self.assertEqual(totals, {(made, escaped, faces)})
            self.assertEqual(owned, cells)
            self.assertEqual(escaped > 0, mode == "blocks-scaled")

    def test_ownership_traffic_and_rank_histories(self):
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r, workers=w):
                suffix = f"-n{n}-r{r}-t{w}"
                audit(self.cases["prior"+suffix], self.cases["trial"+suffix])

    def test_changed_rank_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        for label in ("prefix-n4-r2-t1", "restart-n4-r4-t2"):
            old = without_timing(self.earlier[label])
            new = recover(self.cases[label])
            old["case"] = new["case"]
            histories(old, new)
        label = "fault-n4-r4-t1"
        expected = deepcopy(self.earlier[label]["faults"])
        self.assertEqual(len(expected), 4)
        for i, events in enumerate(expected):
            events.insert(3, f"BLOCKFAULTS {i} finite missing rollback retry")
        self.assertEqual(self.cases[label]["faults"], expected)

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r3-t2"]
        trial = self.cases["trial-n4-r3-t2"]
        for tag, column, why in [
                ("BLOCKS 0 1", 3, "block count"),
                ("BLOCKS 0 4", 4, "block count"),
                ("BLOCKS 0 8", 5, "distance"),
                ("BLOCKS 0 16", 6, "distance"),
                ("PAIRING 0 3", 9, "block publication"),
                ("PAIRING 0 4", 10, "block publication"),
                ("PLANES 0 4", 3, "face inventory"),
                ("ROUTE 0 2", -2, "exchanges changed"),
                ("ROUTE 0 16", -1, "exchanges changed"),
                ("COST 0", -1, "receive total"),
                ("COST 0", -2, "exchanges changed")]:
            with self.subTest(tag=tag, column=column):
                changed = deepcopy(trial)
                log = changed["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(log) if s.startswith(tag+" "))
                fields = log[j].split()
                fields[column] = str(int(fields[column])+1)
                log[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, why):
                    audit(old, changed)
        for duplicate in (True, False):
            changed = deepcopy(trial)
            log = changed["ranks"][0]["diagnostics"]
            entry = next(s for s in log if s.startswith("BLOCKS 0 8 "))
            if duplicate:
                log.append(entry)
            else:
                log.remove(entry)
            with self.assertRaisesRegex(ValueError, "BLOCKS clock"):
                audit(old, changed)
        changed = deepcopy(trial)
        trace = changed["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(trace) if s.startswith("TICK 0 2 "))
        trace[j] = trace[j][:-1] + ("1" if trace[j][-1] == "0" else "0")
        with self.assertRaisesRegex(ValueError, "intermediate checkpoint"):
            audit(old, changed)


if __name__ == "__main__":
    unittest.main()
