"""Cross-check the reduced opening analysis with the matched native pilot."""

import hashlib
import json
from pathlib import Path
import unittest

from split_symbol import RADII, SIZES, response
from verify_split_symbol import LIMIT, SUMMARY


ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave"


class RegisteredResponse(unittest.TestCase):
    def compare(self, saved, computed):
        if isinstance(saved, (int, float)):
            self.assertAlmostEqual(computed, saved, delta=LIMIT)
        elif isinstance(saved, dict):
            self.assertEqual(set(saved), set(computed))
            for key, value in saved.items():
                self.compare(value, computed[key])
        elif isinstance(saved, list):
            self.assertEqual(len(saved), len(computed))
            for a, b in zip(saved, computed):
                self.compare(a, b)
        else:
            self.assertEqual(saved, computed)

    def test_registered_matrix(self):
        raw = (ROOT / "split-symbol-20261215/response.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "c171fc267b8a7cc81f6e83e2bbd4c3822eb56e38bf062f90970e5dda3779d77e")
        data = json.loads(raw)
        pilot = (ROOT / "split-projection-20261215/summary.json").read_bytes()
        self.assertEqual(hashlib.sha256(pilot).hexdigest(), SUMMARY)
        self.assertEqual(data["summary_sha256"], SUMMARY)
        measured = json.loads(pilot)
        self.assertEqual(data["source"], measured["source"])
        self.assertEqual(data["stage"], "initial")
        self.assertIs(data["whole_C02"], False)
        self.assertEqual(len(data["checks"]), 12)
        expected = response(8, RADII[0])["responses"]
        for pair, row in measured["pairs"].items():
            for arm in ("original", "projected"):
                errors = data["checks"][arm+"-"+pair]
                self.assertEqual(set(errors), {"target", "potential", "magnetic", "L1_over_amplitude"})
                for value in errors.values():
                    self.assertTrue(0 <= value <= LIMIT)
                self.assertAlmostEqual(row[arm]["initial"]["B_L1_over_amplitude"],
                                       expected[arm]["L1_over_amplitude"], delta=LIMIT)
        self.compare(data["predictions"], [response(n, r) for n in SIZES for r in RADII])


if __name__ == "__main__":
    unittest.main()
