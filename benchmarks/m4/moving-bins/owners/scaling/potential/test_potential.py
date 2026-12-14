"""Deterministic checks on the archived measurements, without launching MPI."""
import json
import unittest

from verify import REFERENCE, archive, verify


class PotentialAudit(unittest.TestCase):
    def setUp(self):
        self.data = archive()

    def test_complete_replay(self):
        expected = json.loads((REFERENCE / "summary.json").read_bytes())
        self.assertEqual(verify(self.data), expected)

    def test_wrong_parent(self):
        self.data["restart"]["case"]["parent"] = self.data["gas"]["checkpoint"]
        with self.assertRaisesRegex(ValueError, "pending restart"):
            verify(self.data)

    def test_missing_potential(self):
        rows = self.data["pot16"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("POTENTIAL ")))
        with self.assertRaisesRegex(ValueError, "potential count"):
            verify(self.data)

    def test_full_rank_log_contains_other_stages(self):
        for case in ("lin8", "pot8"):
            self.data[case]["ranks"][0]["diagnostics"].append(
                "openmhd-halo rank=0 stage=moving-gas mode=sparse calls=12")
        self.assertEqual(verify(self.data), json.loads((REFERENCE / "summary.json").read_bytes()))

    def test_duplicate_transport(self):
        rows = self.data["pot8"]["ranks"][0]["diagnostics"]
        rows.append(next(v for v in rows if "stage=moving-potential" in v))
        with self.assertRaisesRegex(ValueError, "potential transport count"):
            verify(self.data)

    def test_bad_traffic(self):
        rows = self.data["pot16"]["ranks"][1]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith("POTENTIAL "))
        fields = rows[i].split()
        fields[-1] = str(int(fields[-1])+1)
        rows[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "row balance"):
            verify(self.data)

    def test_changed_magnetic_divergence(self):
        rows = self.data["pot8"]["ranks"][0]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith("DIVB "))
        rows[i] = rows[i][:-64] + "0"*64
        with self.assertRaisesRegex(ValueError, "rank differences"):
            verify(self.data)

    def test_changed_intermediate_checkpoint(self):
        for r in self.data["pot16"]["ranks"]:
            r["trace"][2] = r["trace"][2][:-64] + "f"*64
        with self.assertRaisesRegex(ValueError, "serial trajectory"):
            verify(self.data)

    def test_missing_failure_probe(self):
        self.data["fault"]["ranks"][-1]["trace"] = []
        with self.assertRaisesRegex(ValueError, "collective failure"):
            verify(self.data)


if __name__ == "__main__":
    unittest.main()
