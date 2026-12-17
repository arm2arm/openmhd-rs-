"""Regression checks for shared Lloyd operator metrics, including idle ranks."""
import copy
import unittest

import verify_faces as face


class OperatorFaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slurm, cls.images = face.parent.replay.load(face.DATA/"openmpi.zip", "slurm.json")
        cls.mpich, cls.other = face.parent.replay.load(face.DATA/"mpich.zip", "reana.json")

    def test_registered_comparison(self):
        for name, digest in (("openmpi.zip", "fa27aa357c6eb17cd64edb3b4b1d8d314b02d90a6bae300f220fd8e1d15a48d8"), ("mpich.zip", "035952c1359b04624ba4c7ba0208547e173643b1f1b93bc22059e9f972f6f0a9")):
            self.assertEqual(face.parent.replay.sha((face.DATA/name).read_bytes()), digest)
        t, c, a = face.measure(self.slurm, self.images)
        self.assertEqual(len(t), 12)
        self.assertEqual(len(c), 8)
        self.assertEqual(a[8, "shared"][1], 0)
        self.assertEqual(a[8, "audit"][1], 0)
        self.assertGreaterEqual(a[8, "control"][1], a[8, "control"][0])
        self.assertIn("\n".join(face.tables(t, c, a)), (face.HERE/"README.md").read_text())
        face.reana(self.mpich, self.other)

    def rejected(self, name, field, value, why, rank=-1, tag="OPFACES"):
        d = copy.deepcopy(self.slurm)
        lines = d["cases"][name]["ranks"][rank]["operator"]
        j = next(i for i, s in enumerate(lines) if s.startswith(tag + " "))
        row = lines[j].split()
        row[field] = str(value)
        lines[j] = " ".join(row)
        with self.assertRaisesRegex(ValueError, why):
            face.measure(d, self.images)

    def test_dense_recovery_only_on_last_rank(self):
        self.rejected("distributed96-2", 4, 4061, "metric allocation")

    def test_reopening_must_stay_shared(self):
        self.rejected("audit8", 6, 0, "wrong surface table", tag="OPENFACES")

    def test_control_requires_storage(self):
        self.rejected("control8-2", 4, 0, "metric allocation")

    def test_no_audit_cost_in_timings(self):
        self.rejected("distributed8-1", 7, 1, "unexpected access bitset")

    def test_wrong_rank_or_step(self):
        self.rejected("small4", 1, 0, "face inventory identity")
        self.rejected("p96", 2, 0, "face inventory coverage")

    def test_wrong_global_count(self):
        self.rejected("audit96", 3, 5000, "face count")

    def test_impossible_coverage(self):
        self.rejected("idle", 7, 538, "metric counts", rank=4)

    def test_missing_reopening(self):
        d = copy.deepcopy(self.slurm)
        d["cases"]["audit96"]["ranks"][7]["operator"].pop()
        with self.assertRaisesRegex(ValueError, "face inventory coverage"):
            face.measure(d, self.images)

    def test_prior_reader_cannot_be_substituted(self):
        d = copy.deepcopy(self.slurm)
        d["cases"]["control96-3"]["ranks"][0]["parent"].clear()
        with self.assertRaisesRegex(ValueError, "parent report count"):
            face.measure(d, self.images)

    def test_mpich_dropped_metric_inventory(self):
        d = copy.deepcopy(self.mpich)
        last = d["cases"]["restart8"]["ranks"][-1]
        last["diagnostics"] = [s for s in last["diagnostics"] if not s.startswith("OPFACES ")]
        with self.assertRaisesRegex(ValueError, "face inventory coverage"):
            face.reana(d, self.other)


if __name__ == "__main__":
    unittest.main()
