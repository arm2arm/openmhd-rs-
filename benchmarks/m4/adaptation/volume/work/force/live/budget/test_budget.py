"""Replay the three source terms and reject force, geometry and work corruption."""
import json
import lzma
import math
import unittest
from unittest.mock import patch

import budget
from budget import HERE, LEVELS, METHODS, REFERENCE, SOURCE, analyze, sha

DATA = REFERENCE / "m4_face_work" / SOURCE[:10]


class BudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((DATA/"checks.json").read_bytes())
        raw = (DATA/"components.json.xz").read_bytes()
        if sha(raw) != cls.report["archive"]:
            raise ValueError("archive checksum")
        cls.records = json.loads(lzma.decompress(raw))

    def test_components(self):
        required = {f"{m}-{n}" for n in LEVELS for m in METHODS}
        self.assertEqual(self.report["source"], SOURCE)
        self.assertEqual(self.report["binary"], "c4d60aed78d6fb636501b0cc9dac3cac7ff4940e1de12fc129a4aab39952de00")
        self.assertEqual(set(self.report["cases"]), required)
        self.assertEqual(set(self.records), required)
        self.assertEqual(set(self.report["scripts"]), {"PLAN.md", "budget.py", "spectral.py"})
        for file, digest in self.report["scripts"].items():
            self.assertEqual(sha((HERE/file).read_bytes()), digest)
        for key in sorted(required):
            with self.subTest(case=key):
                rec = self.report["cases"][key].copy()
                rec.pop("job")
                digest = rec.pop("sha256")
                self.assertEqual(sha((json.dumps(rec, sort_keys=True, allow_nan=False)+"\n").encode()), digest)
                self.assertEqual(key, f"{rec['method']}-{rec['level']}")
                self.assertEqual((rec["source"], rec["binary"]), (SOURCE, self.report["binary"]))
                text = self.records[key]
                self.assertEqual(sha(text.encode("ascii")), rec["trace"])
                actual = analyze(text, rec["method"], rec["level"])
                self.assertEqual(set(actual["errors"]), set(rec["errors"]))
                self.assertLessEqual(max(rec["errors"].values()), 1e-10)
                for a, b in zip([actual["sums"], *actual["intervals"]],
                                [rec["sums"], *rec["intervals"]], strict=True):
                    self.assertEqual(set(a), set(b))
                    for component, v in a.items():
                        self.assertTrue(math.isclose(v, b[component], abs_tol=1e-14, rel_tol=1e-11),
                                        (component, v, b[component]))

    def test_reject_swapped_sources(self):
        lines = self.records["direct-1"].splitlines()
        row = lines[1].split()
        row[3:9] = row[6:9] + row[3:6]
        lines[1] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "source acceleration"):
            analyze("\n".join(lines), "direct", 1)

    def test_reject_displaced_assignment_with_unit_sum(self):
        lines = self.records["direct-1"].splitlines()
        row = lines[1].split()
        row[10], row[12] = row[12], row[10]
        self.assertNotEqual(row[10], row[12])
        lines[1] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "historical assignment"):
            analyze("\n".join(lines), "direct", 1)

    def test_reject_missing_gas_work(self):
        original = budget.kicks

        def lost(*args):
            rates = original(*args)
            rates[1] = 0.
            return rates

        with patch.object(budget, "kicks", lost), self.assertRaisesRegex(ValueError, "applied work"):
            analyze(self.records["direct-1"], "direct", 1)

    def test_reject_wrong_epoch(self):
        with self.assertRaisesRegex(ValueError, "source epoch"):
            analyze(self.records["direct-1"].replace("ENERGY 0 ", "ENERGY 3 ", 1), "direct", 1)


if __name__ == "__main__":
    unittest.main()
