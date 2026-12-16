"""Check synchronized owner records across rebalancing, output and restart."""
import gzip
import json
from pathlib import Path
import unittest

from matched_lloyd import SlurmChecks
from owner_parent import undo_parent
from compact_run import require, sha
import plane_rows
import test_plane_replay as previous
from test_opening_support import compare_builds

SOURCE = "7dc8dd4a921701c14c805d7e2289d0e93b7f2d8c"
BINARY = "33de231538c9fff93fad1a6a536359c497bb5e5fa1e3e93d9c7a0d93e90f6da5"
RUNNER = "5f9a8e74ab9ab9eb4dc52b20fdc63ee79a2e0c0fff0fd9d35a7eb75234b17d38"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_owner_parent").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left = {k: plane_rows.without_timing(v) for k, v in old.items()}
    right = {k: plane_rows.without_timing(undo_parent(v)) for k, v in new.items()}
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class OwnerParent(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "b7ab6d9183f7037f36066271c7d083c16295188755d2551935221813d8a2a83f")
        self.assertEqual(sha(new), "1bb5e2573fc39229c1c04916bbcc73244d511c70f3ed27904a4ec2f15f32c21b")
        self.assertEqual(sha(DATA / "parent_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_separate_opening_and_closing_cuts(self):
        for ranks, first, held in [(3, [21, 22, 21], [16, 16, 32]),
                                   (8, [8]*8, [6, 6, 6, 6, 6, 10, 12, 12])]:
            doc = self.new[f"trial-n4-r{ranks}-t{2 if ranks == 3 else 1}"]
            for t, want in [(1, first), (5, held), (9, held), (13, held)]:
                self.assertEqual([int(line.split()[4]) for i, r in enumerate(doc["ranks"])
                                  for line in r["diagnostics"]
                                  if line.startswith(f"BACKUP {i} {t} ")], want)

    def test_no_owner_parent_on_prescribed_motion(self):
        doc = self.new["trial-n8-r4-t2"]
        doc["ranks"][0]["diagnostics"].append("ACCEPTED 0 4 512 128 22648")
        with self.assertRaisesRegex(ValueError, "ACCEPTED clock"):
            undo_parent(doc)

    def test_missing_reopening_after_restart(self):
        doc = self.new["restart-n4-r4-t2"]
        rows = doc["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("RESUPPLY 0 3 ")))
        with self.assertRaisesRegex(ValueError, "RESUPPLY clock"):
            undo_parent(doc)

    def test_backup_cannot_follow_the_next_cut(self):
        doc = self.new["trial-n4-r3-t2"]
        rows = doc["ranks"][1]["diagnostics"]
        idx = next(i for i, s in enumerate(rows) if s.startswith("BACKUP 1 5 "))
        rows[idx] = "BACKUP 1 5 64 22 3992"
        with self.assertRaisesRegex(ValueError, "rollback changed prior ownership"):
            undo_parent(doc)

    def test_wrong_owner_at_synchronization(self):
        doc = self.new["trial-n4-r4-t2"]
        for i, n in [(0, 24), (3, 12)]:
            rows = doc["ranks"][i]["diagnostics"]
            j = next(j for j, s in enumerate(rows) if s.startswith(f"ACCEPTED {i} 16 "))
            rows[j] = f"ACCEPTED {i} 16 64 {n} {120 + 176*n}"
        with self.assertRaisesRegex(ValueError, "wrong closing share"):
            undo_parent(doc)

    def test_separate_check_after_migration(self):
        for size, workers, charge in [(3, 2, 2640), (8, 1, 1056)]:
            name = f"trial-n4-r{size}-t{workers}"
            rows = self.new[name]["ranks"][0]["diagnostics"]
            j = next(i for i, s in enumerate(rows) if s.startswith("COST "))
            before = rows[j]
            words = before.split()
            # Remove exactly the writer's three extra backup deltas.
            words[-1] = str(int(words[-1]) - charge)
            rows[j] = " ".join(words)
            with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
                replay(self.old, self.new)
            rows[j] = before

    def test_missing_transfer(self):
        doc = self.new["trial-n4-r3-t2"]
        rows = doc["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(rows) if s.startswith("TICK 0 6 "))
        parts = rows[j].split()
        parts[5] = "0"
        rows[j] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, "migration coverage"):
            undo_parent(doc)

    def test_records_and_traffic(self):
        for token, field, reason in [
                ("ACCEPTED 1 4", 5, "accepted coverage"),
                ("RESUPPLY 1 5", 5, "state exchange"),
                ("ROUTE 1 5", -2, "work or exchanges changed"),
                ("ROUTE 1 4", -1, "work or exchanges changed"),
                ("COST 1", -1, "work or exchanges changed")]:
            with self.subTest(token=token):
                rows = self.new["trial-n4-r4-t2"]["ranks"][1]["diagnostics"]
                j = next(i for i, s in enumerate(rows) if s.startswith(token + " "))
                before = rows[j]
                words = before.split()
                words[field] = str(int(words[field]) + 1)
                rows[j] = " ".join(words)
                with self.assertRaisesRegex(ValueError, reason):
                    replay(self.old, self.new)
                rows[j] = before


class SlurmParent(SlurmChecks, unittest.TestCase):
    def test_corruption_and_retry_across_migration(self):
        self.check_recovery(DATA, SOURCE, 5479,
                            "b6e315658ab251c5a5df19c8790ea697fc4490c63a11d9591beec6edbcbd83cf",
                            "7ff3a4e69b2d309b614690bce9d6d60d16e4a57520db771073fd46422a36c17e")

    def test_placements_and_checkpoints(self):
        self.check_native(DATA, previous.DATA, 5484,
                          "83d60d93742b007082ba38df83dd899704ae6542e8b2c76d3d8c677b0c8136f9",
                          "4b2741b95aa87f152c5b4abe4d5a6f3c43f3d33e8267265ff8dfd24266b8566f",
                          "64e109a13edc521266baa8206a96684f651c959637cf5ddd41731b0ebeec31cd")
        self.check_placements(DATA, (
                (1, 5484, "bb935254468f2cf918cd96f89e53e50d8e20a3756ede97008ea96def13870206", "c8a1a69485edaeac14e0400ccca166c39bde0e98a78facf36f2264d0c225063a"),
                (2, 5485, "d87aefee45db9f5f55f77bb609c1cb29795978ced313079965ee64ba810b6647", "02ca341dcbf3be74dff5ceea62b68217ad20cf3dd3a56d1dc94ad4cdc2d3172c")), undo_parent)


if __name__ == "__main__":
    unittest.main()
