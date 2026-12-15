"""Replay paired supported geometry measurements and exercise corrupted records."""
import json
from pathlib import Path
import unittest

from supported import DIRECT, SOURCE, compare, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_supported_geometry").resolve() / SOURCE[:10]


class SupportedGeometry(unittest.TestCase):
    def setUp(self):
        path = DATA / "matrix.json"
        self.assertEqual(sha(path), "f81793d43c78006cbf22b9ff148a4e497db38dc768d47b84e4f0b0e58a7a4b4f")
        self.raw = json.loads(path.read_bytes())
        self.rows = self.raw["records"]
        self.cases = {r["case"]: r for r in self.rows}

    def test_paired_results(self):
        self.assertEqual(self.raw["build"], 4292)
        self.assertEqual(self.raw["features"], ["large-geometry-budget"])
        self.assertEqual(self.raw["runner"], "8c2387b9f6f2b40192723f2fbc344a511dac677f")
        self.assertEqual(self.raw["launch"], sha(HERE/"supported.sh"))
        self.assertEqual(self.rows[0]["verifier"], "8873d457ccba30bd97a63ee75d9be1bbf872d28eca7ee56474fff76f8afa85f7")
        self.assertEqual({r["job"] for r in self.rows}, set(range(4293, 4303)))
        self.assertEqual(self.raw["summary"], summarize(self.rows))
        self.assertEqual(sum(r["cells"] == 0 for r in self.cases["product 1 4 1"]["rows"]), 3)

    def direct(self):
        path = DATA.parent / DIRECT[:10] / "matrix.json"
        self.assertEqual(sha(path), "3bdd62c9121e65dda125cc80e0fb25219c1a453db3a127269b5c37164c0c8357")
        return json.loads(path.read_bytes())

    def test_direct_and_hybrid_product_catalogues(self):
        direct = self.direct()
        self.assertEqual(direct["build"], 4314)
        self.assertEqual(direct["runner"], "9904190665bd466a780971d2a784aff71df51cc9")
        self.assertEqual(direct["launch"], sha(HERE/"supported.sh"))
        self.assertEqual(direct["records"][0]["verifier"], sha(HERE/"supported.py"))
        for key in ("features", "toolchain", "affinity"):
            self.assertEqual(direct[key], self.raw[key])
        self.assertEqual({r["job"] for r in direct["records"]}, set(range(4315, 4327)))
        self.assertEqual(summarize(direct["records"]), direct["summary"])
        compare(self.rows, direct["records"])

    def test_changed_counts_across_builds(self):
        latest = self.direct()["records"]
        case = next(r for r in latest if r["case"] == "irregular 16 8 1")
        case["rows"][0]["control"] += 1
        with self.assertRaisesRegex(ValueError, "changed count or traffic"):
            compare(self.rows, latest)

    def test_wrong_owner_or_extra_byte(self):
        case = self.cases["irregular 16 8 1"]
        row = case["rows"][0]
        for field in ("rank", "cells", "body", "received", "peer"):
            row[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(case)
            row[field] -= 1

    def test_product_and_idle_supports(self):
        case = self.cases["product 1 4 1"]
        for row in case["rows"]:
            row["supports"] += 1
            with self.subTest(rank=row["rank"]), self.assertRaises(ValueError):
                verify(case)
            row["supports"] -= 1

    def test_hybrid_mismatch(self):
        case = self.cases["irregular 8 4 2"]
        case["rows"][1]["supports"] -= 1
        with self.assertRaisesRegex(ValueError, "hybrid inventory"):
            summarize(self.rows)

    def test_binding_and_completeness(self):
        case = self.cases["irregular 8 4 2"]
        case["rows"][1]["cpus"] = case["rows"][0]["cpus"]
        with self.assertRaisesRegex(ValueError, "binding"):
            verify(case)
        with self.assertRaisesRegex(ValueError, "incomplete matrix"):
            summarize(self.rows[:-1])


if __name__ == "__main__":
    unittest.main()
