"""Audit the motion archive against the previously checked geometry cut."""
import json
from pathlib import Path
import unittest

from motion import REFERENCE, SOURCE, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference").resolve()


class LocalMotion(unittest.TestCase):
    def setUp(self):
        path = DATA / "m3_local_motion" / SOURCE[:10] / "matrix.json"
        previous = DATA / "m3_supported_geometry/4435e77a66/matrix.json"
        self.assertEqual(sha(path), "dd56680da2648cd92849b8a2961d11cc9dfad85e2374443427c0679af2a81984")
        self.assertEqual(sha(previous), REFERENCE)
        self.raw = json.loads(path.read_bytes())
        self.prior = json.loads(previous.read_bytes())
        self.cases = {r["case"]: r for r in self.raw["records"]}
        self.case = self.cases["irregular 16 8 1"]

    def test_motion_matrix(self):
        self.assertEqual(self.raw["build"], 4329)
        self.assertEqual(self.raw["reference"], REFERENCE)
        self.assertEqual(self.raw["runner"], "6590b8a3d458fb8fcacc34d795a7cfdef9d5c6dd")
        self.assertEqual(self.raw["launch"], sha(HERE/"motion.sh"))
        self.assertEqual(self.case["verifier"], sha(HERE/"motion.py"))
        for key in ("features", "toolchain", "affinity"):
            self.assertEqual(self.raw[key], self.prior[key])
        self.assertEqual({r["job"] for r in self.raw["records"]}, set(range(4330, 4342)))
        self.assertEqual(self.raw["summary"], summarize(self.raw["records"], self.prior))

    def test_wrong_owner_or_velocity_byte(self):
        row = self.case["rates"][0]
        for field in ("rank", "cells", "faces", "imports", "payload", "validation"):
            row[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(self.case, self.prior)
            row[field] -= 1

    def test_nonfinite_or_excessive_rate(self):
        row = self.case["rates"][0]
        for key in ("cell", "face", "volume"):
            before = row[key]
            for bad in (float("nan"), -1e-18, 2.001e-12):
                row[key] = bad
                with self.subTest(field=key, bad=bad), self.assertRaisesRegex(ValueError, "closure"):
                    verify(self.case, self.prior)
            row[key] = before

    def test_stale_geometry(self):
        self.case["rows"][0]["supports"] -= 1
        with self.assertRaisesRegex(ValueError, "geometry regression"):
            verify(self.case, self.prior)

    def test_idle_import_and_missing_rank(self):
        case = self.cases["product 1 4 1"]
        row = next(r for r in case["rates"] if r["cells"] == 0)
        row.update(imports=1, payload=72)
        with self.assertRaisesRegex(ValueError, "subscriptions"):
            verify(case, self.prior)
        case["rates"].pop()
        with self.assertRaisesRegex(ValueError, "missing rank"):
            verify(case, self.prior)


if __name__ == "__main__":
    unittest.main()
