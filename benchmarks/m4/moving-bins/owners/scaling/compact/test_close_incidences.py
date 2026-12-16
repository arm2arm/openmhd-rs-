"""Validate distributed cell fans, measured allocations and third-party motion."""
from copy import deepcopy
from pathlib import Path
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows, sha
from compare_checkpoints import histories
from flux_moments import check_counts
from review_rows import verify as verify_reviews
from plane_rows import without_timing
from incidence_rows import audit, recover
import test_close_blocks as baseline

SOURCE = "a60865c21dc0a6a459f81fb9e47f54e5c405339e"
BINARY = "fd76276e74b71a0b2e911788673dce869fb11ab95965841b8f2cf454eb9bf535"
FAULT = "e0ef093f7a5467376194573826f837cd910f9d511738a87ed58751fb179ea868"
RUNNER = "fd661b173ecbd90b9799625f45dd17b418f3381dc61ba21e4c832e9c6752f4e1"
ARCHIVE = "8ecc0e1e86ba40c02c4a02180d0eb633fef8a336d70c31fe27986c9470cc2e59"
DRIFT_RUNNER = "2bd1e81a4bc4298a50aa334f6c8840679d3cff57582b812c9c2be42078bfe7da"
DRIFT = "b8c7d0b302714b8b8750ada2c7cb0ce6dfe9caa9722004140cc50bc98afc9347"
DATA = ROOT / "m3_owner_incidences" / SOURCE[:10]


class OwnerIncidences(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "incidence_case.py.txt"
    fault_binary = FAULT

    def history_record(self, label):
        return recover(self.cases[label])[0]

    def test_multiple_tiles_idle_rank_and_scaled_domain(self):
        self.assertEqual(self.builds["mpi"]["drift-sites"], DRIFT)
        self.assertEqual(sha((DATA / "drift_case.py.txt").read_bytes()), DRIFT_RUNNER)
        geometry = self.current.load()["geometry"]
        self.assertEqual(set(geometry), {"owned-n16-r8-t1", "owned-idle-n16-r4-t2",
                                         "owned-scaled-n4-r4-t1", "owned-idle-n2-r4-t1"})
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
            made = escaped = owned = faces = sides = third_party = 0
            totals = set()
            owners, imports, ledgers, moments, surfaces = [], [], [], [], []
            for rank, lines in enumerate(doc["ranks"]):
                *measurements, drift = [line.split() for line in lines]
                self.assertEqual([row[:2] for row in measurements], [
                    [tag, str(rank)] for tag in ("BLOCKS", "INCIDENCES", "POLYGONS", "TENSORS", "REVIEWS", "PAIRED")])
                self.assertEqual(drift[:5], ["DRIFT", mode, str(n), str(case["workers"]), str(rank)])
                num, indexed, total, incident, *_ = map(int, drift[5:])
                blocks, links, polygons, tensors, reviews, paired = [
                    list(map(int, row[2:])) for row in measurements]
                here, other, explicit, remote = blocks
                lists, links_here, slots, width, motions, third = links
                self.assertEqual(lists, num)
                self.assertTrue(incident <= links_here <= 2 * incident and 4*lists <= links_here <= slots)
                self.assertTrue(width > 0 and 0 <= third <= total-incident)
                self.assertEqual(motions, incident + third)
                self.assertEqual(third, tensors[2])
                sides += links_here
                third_party += third
                _, _, _, local, sent, got, *_ = paired
                idle = mode == "owned-idle" and rank == size-1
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
                self.assertEqual(sent, 192*here + 113*num + 41*local + 8*explicit)
                self.assertEqual(got, 192*other + 113*(cells-num) + 41*(total-local) + 8*remote)
                if idle:
                    self.assertEqual((lists, links_here, slots, motions, third), (0, 0, 0, 0, 0))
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
            self.assertEqual(sides, 2*faces)
            self.assertGreater(third_party, 0)
            self.assertEqual(escaped > 0, mode == "owned-scaled")

    def test_ownership_traffic_and_rank_histories(self):
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r, workers=w):
                suffix = f"-n{n}-r{r}-t{w}"
                audit(self.cases["prior"+suffix], self.cases["trial"+suffix])

    def test_published_tables_match_receipts(self):
        from incidence_tables import tables

        report = Path(__file__).with_name("OWNER_INCIDENCES.md").read_text(encoding="utf-8")
        expected = [line for group in tables(self.current.load()) for line in group]
        actual = [line for line in report.splitlines() if line.startswith("| ") and line[2:3].isdigit()]
        self.assertEqual(actual, expected)

    def test_changed_rank_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        for label in ("prefix-n4-r2-t1", "restart-n4-r4-t2"):
            old = without_timing(self.earlier[label])
            new, _ = recover(self.cases[label])
            old["case"] = new["case"]
            histories(old, new)
        label = "fault-n4-r4-t1"
        expected = deepcopy(self.earlier[label]["faults"])
        self.assertEqual(len(expected), 4)
        for i, events in enumerate(expected):
            events.insert(events.index(f"BLOCKFAULTS {i} finite missing rollback retry"),
                          f"SIDEFAULTS {i} surface rollback retry")
        self.assertEqual(self.cases[label]["faults"], expected)

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r3-t2"]
        trial = self.cases["trial-n4-r3-t2"]
        for tag, column, why in [
                ("INCIDENCES 0 2", 3, "cell list count"),
                ("INCIDENCES 0 4", 4, "incidence coverage"),
                ("INCIDENCES 0 5", 5, "allocated bytes"),
                ("INCIDENCES 0 6", 6, "side width"),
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
            entry = next(s for s in log if s.startswith("INCIDENCES 0 8 "))
            if duplicate:
                log.append(entry)
            else:
                log.remove(entry)
            with self.assertRaisesRegex(ValueError, "INCIDENCES clock"):
                audit(old, changed)
        changed = deepcopy(trial)
        trace = changed["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(trace) if s.startswith("TICK 0 2 "))
        trace[j] = trace[j][:-1] + ("1" if trace[j][-1] == "0" else "0")
        with self.assertRaisesRegex(ValueError, "intermediate checkpoint"):
            audit(old, changed)


if __name__ == "__main__":
    unittest.main()
