"""Exercise the frozen inputs and the geometry, ownership and timing gates."""
import copy
import unittest

from verify import DATA, HERE, check_slurm, check_reana, replay, tables


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slurm, cls.images = replay.load(DATA/"openmpi.zip", "slurm.json")
        cls.reana, cls.other = replay.load(DATA/"mpich.zip", "reana.json")

    def test_registered_comparison(self):
        for name, digest in (
            ("openmpi.zip", "c4fb1cecb8367544ba04ca5fdf258a0c33b3c16a7c7999632db76a8653fb19b4"),
            ("mpich.zip", "25877833f4f9e67f653ab10c9ec0dfd218448ae2a869b8f601b734455f95f535"),
        ):
            self.assertEqual(replay.sha((DATA/name).read_bytes()), digest)
        timings, inventory = check_slurm(self.slurm, self.images)
        self.assertEqual(len(timings), 12)
        self.assertEqual(set(inventory), {(4,4), (4,96), (8,8), (8,96)})
        self.assertIn("\n".join(tables(timings, inventory)), (HERE/"README.md").read_text())
        check_reana(self.reana, self.other)

    def test_missing_audit_or_pair(self):
        for key in ("audit96", "control8-2", "distributed96-3"):
            d = copy.deepcopy(self.slurm)
            del d["cases"][key]
            with self.assertRaisesRegex(ValueError, "inventory"):
                check_slurm(d, self.images)

    def changed(self, case, rank, field, delta, why):
        d = copy.deepcopy(self.slurm)
        lines = d["cases"][case]["ranks"][rank]["parent"]
        row = lines[0].split()
        row[field] = str(int(row[field]) + delta)
        lines[0] = " ".join(row)
        with self.assertRaisesRegex(ValueError, why):
            check_slurm(d, self.images)

    def test_skipped_serial_geometry_comparison(self):
        self.changed("audit8", 7, 2, -1, "parent identity")

    def test_changed_clip_or_face_owner_count(self):
        for field in (5,6):
            self.changed("distributed96-1", 95, field, 1, "balanced assignment|one producer")

    def test_stale_certificate_count(self):
        self.changed("distributed8-2", 0, 10, 1, "work agreement")

    def test_idle_reader_receives_a_clip(self):
        d = copy.deepcopy(self.slurm)
        ranks = d["cases"]["idle"]["ranks"]
        i = next(i for i, rank in enumerate(ranks) if rank["parent"][0].split()[5] == "1")
        for j in (i,4):
            row = ranks[j]["parent"][0].split()
            row[5] = str(int(j == 4))
            ranks[j]["parent"][0] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "idle clip reader"):
            check_slurm(d, self.images)

    def test_lost_control_and_timer(self):
        d = copy.deepcopy(self.slurm)
        d["cases"]["control8-2"]["assembly"] = "distributed"
        with self.assertRaisesRegex(ValueError, "reader and assembly"):
            check_slurm(d, self.images)
        self.changed("distributed96-3", 3, 11, 10**12, "nested timers")

    def test_last_rank_endpoint(self):
        d = copy.deepcopy(self.slurm)
        d["cases"]["distributed96-2"]["ranks"][-1]["trace"][-1] += "0"
        with self.assertRaisesRegex(ValueError, "physical trace"):
            check_slurm(d, self.images)

    def test_missing_mpich_audit(self):
        d = copy.deepcopy(self.reana)
        r = d["cases"]["restart8"]["ranks"][3]
        r["diagnostics"] = [s for s in r["diagnostics"] if not s.startswith("PARENT ")]
        with self.assertRaisesRegex(ValueError, "parent report count"):
            check_reana(d, self.other)

    def test_mpich_timer_outside_restart(self):
        d = copy.deepcopy(self.reana)
        rows = d["cases"]["restart4"]["ranks"][0]["diagnostics"]
        i = next(i for i, s in enumerate(rows) if s.startswith("PARENT "))
        row = rows[i].split()
        row[11] = str(10**12)
        rows[i] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "MPICH nested timers"):
            check_reana(d, self.other)

    def test_cross_build_serial_identity(self):
        d = copy.deepcopy(self.slurm)
        rows = d["cases"]["serial4"]["ranks"][0]["trace"]
        fields = rows[0].split()
        fields[14] = "1.25"
        rows[0] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "same serial diagnostics"):
            check_slurm(d, self.images)


if __name__ == "__main__":
    unittest.main()
