"""Offline acceptance checks, including independent edits to the records."""
import copy
import unittest

from replay import DATA, HERE, load, mpich, openmpi, serial_rows, sha, summary, tables


class Restart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slurm, cls.images = load(DATA / "openmpi.zip", "slurm.json")
        cls.reana, cls.other = load(DATA / "mpich.zip", "reana.json")

    def test_registered_comparison(self):
        for name, digest in (
            ("openmpi.zip", "43eb8234264f3330279826c97b079da0e502ce536f2e9df1feab4913876458c6"),
            ("mpich.zip", "2dcc786d67cb5c5158b8c5d42fd068c6d5c708cfb15ceb541a4af24248263565"),
        ):
            self.assertEqual(sha((DATA / name).read_bytes()), digest)
        measured = openmpi(self.slurm, self.images)
        self.assertIn("\n".join(tables(measured)), (HERE / "README.md").read_text())
        result = summary(measured)
        self.assertEqual([result[f"collective{r}"]["faster"] for r in (8,96)], [True, True])
        mpich(copy.deepcopy(self.reana), self.other)

    def test_distinct_builds(self):
        # Descriptive comparison across builds. Native identity is checked
        # separately against the uninterrupted run of each executable.
        for n in (4, 8):
            ref = serial_rows(self.slurm["cases"][f"serial{n}"], n)
            other = serial_rows(self.reana["cases"][f"serial{n}"], n)
            for x, y in zip(ref, other):
                self.assertEqual(x[:16], y[:16])
                self.assertEqual(x[17], y[17])
            for j, upper in ((16, 4.28e-23), (18, 5.94e-17)):
                largest = max(abs(float(x[j])-float(y[j])) for x,y in zip(ref, other))
                self.assertGreater(largest, 0)
                self.assertLess(largest, upper)

    def test_missing_pair_or_reader_change(self):
        for key in ("collective8-2", "old96-3"):
            doc = copy.deepcopy(self.slurm)
            del doc["cases"][key]
            with self.assertRaisesRegex(ValueError, "inventory"):
                openmpi(doc, self.images)
        doc = copy.deepcopy(self.slurm)
        doc["cases"]["collective96-3"]["reader"] = 0
        with self.assertRaisesRegex(ValueError, "requested reader"):
            openmpi(doc, self.images)

    def test_ledger_at_synchronization(self):
        doc = copy.deepcopy(self.slurm)
        rows = doc["cases"]["serial8"]["ranks"][0]["trace"]
        row = rows[3].split()
        row[3] = "512"
        rows[3] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "serial active"):
            openmpi(doc, self.images)

    def test_last_rank_mismatch(self):
        doc = copy.deepcopy(self.slurm)
        doc["cases"]["collective96-2"]["ranks"][-1]["trace"][-1] += "0"
        with self.assertRaisesRegex(ValueError, "physical trace"):
            openmpi(doc, self.images)

    def test_clock_bytes(self):
        doc = copy.deepcopy(self.slurm)
        field = doc["cases"]["collective8-1"]["ranks"][1]["timing"]
        row = field[0].split()
        row[5] = str(int(row[5])+8)
        field[0] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "witness length"):
            openmpi(doc, self.images)

    def test_shared_cpu_or_early_launch(self):
        doc = copy.deepcopy(self.slurm)
        ranks = doc["cases"]["old8-3"]["ranks"]
        ranks[1]["cpus"] = ranks[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "CPU placement"):
            openmpi(doc, self.images)
        doc = copy.deepcopy(self.slurm)
        doc["schedule"]["collective96-1"][1] = doc["schedule"]["old96-1"][1]
        with self.assertRaisesRegex(ValueError, "allocation times"):
            openmpi(doc, self.images)

    def test_substituted_mpich_parent(self):
        doc = copy.deepcopy(self.reana)
        doc["cases"]["restart8"]["case"]["parent"] = doc["cases"]["prefix4"]["checkpoint"]
        with self.assertRaisesRegex(ValueError, "MPICH parent"):
            mpich(doc, self.other)

    def test_changed_native_file(self):
        images = self.images.copy()
        changed = bytearray(images["p8"])
        changed[-40] ^= 1
        images["p8"] = bytes(changed)
        with self.assertRaisesRegex(ValueError, "checksum"):
            openmpi(self.slurm, images)


if __name__ == "__main__":
    unittest.main()
