"""Replay both periodic directory campaigns and reject inconsistent reports."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from site_cover import FIELDS, SOURCE, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_site_cover").resolve() / SOURCE[:10]
PINS = {
    "pilot.json": ("c3d409e4fd7a916092fa020d5de99b2f2eb28153953a38a2b4ba13668b443534",
                   "d903e1563c639d334222f38df803262e810cc3cf1016923742bb6ba3b2bca9be"),
    "matrix.json": ("d1fb3f5e9028bc2b52f7e054af9784ba2cd5c3bb59b89240e571cbe11b54287a",
                    "5e306032b23994b356dba368282f993db56c21f018cb02bc2b668298757c3d42"),
}


class SiteCover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {key: json.loads((DATA/key).read_bytes()) for key in PINS}
        cls.records = cls.files["matrix.json"]["records"]
        cls.cases = {r["case"]: r for r in cls.records}

    def test_scientific_and_build_identities(self):
        for key, (pin, verifier) in PINS.items():
            raw = self.files[key]
            self.assertEqual(sha(DATA/key), pin)
            self.assertEqual({r["verifier"] for r in raw["records"]}, {verifier})
            self.assertEqual({r["binary"] for r in raw["records"]},
                             {"d5ce6a593478f369d691cc36ae01b4c7210092bb0b219b22cbdec703b0b68a6c"})
            self.assertEqual({r["case"]: verify(r) for r in raw["records"]}, raw["result"])
        self.assertEqual(summarize(self.records), self.files["matrix.json"]["result"])

    def test_repeated_layouts(self):
        first = self.files["pilot.json"]["records"]
        self.assertEqual({r["job"] for r in first}, set(range(4679, 4690)))
        self.assertEqual({r["job"] for r in self.records}, set(range(4690, 4702)))
        self.assertEqual(set(self.cases) - {r["case"] for r in first}, {"product 64 8 1"})
        for old in first:
            rows = self.cases[old["case"]]["rows"]
            for x, y in zip(old["rows"], rows, strict=True):
                for field in FIELDS:
                    if field != "ns":
                        self.assertEqual(x[field], y[field])

    def test_coverage_including_empty_ranks_and_diagonal_contacts(self):
        rows = self.cases["product 1 4 1"]["rows"]
        self.assertEqual(sorted(r["resident"] for r in rows), [0, 0, 0, 1])
        for n in (16, 32, 64):
            for r in self.cases[f"product {n} 8 1"]["rows"]:
                self.assertEqual(r["cells"], (n//2)**3)
                self.assertEqual(r["required"], (n//2+2)**3)
                self.assertEqual(r["resident"], (n//2+4)**3)
        table = self.files["matrix.json"]["result"]
        self.assertEqual(table["irregular 16 8 1"]["max_sites"], 1728)
        self.assertEqual(table["irregular 8 8 1"]["max_sites"], 512)

    def test_incomplete_or_duplicate_layout(self):
        with self.assertRaisesRegex(ValueError, "incomplete matrix"):
            summarize(self.records[1:])
        changed = deepcopy(self.records)
        changed[0]["job"] = changed[1]["job"]
        with self.assertRaisesRegex(ValueError, "job identity"):
            summarize(changed)

    def test_reject_invalid_support_and_wire_counts(self):
        for field, value, reason in [
                ("required", 46657, "coverage"), ("resident", 0, "coverage"),
                ("rounds", 2, "cover"), ("bins", 32, "cover"),
                ("contacts", 0, "support"), ("received", 1, "framing"),
                ("cells", 0, "ownership"), ("rank", 5, "rank order")]:
            with self.subTest(field=field):
                case = deepcopy(self.cases["product 64 8 1"])
                case["rows"][0][field] = value
                with self.assertRaisesRegex(ValueError, reason):
                    verify(case)


if __name__ == "__main__":
    unittest.main()
