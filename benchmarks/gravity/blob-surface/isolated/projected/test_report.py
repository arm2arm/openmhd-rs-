"""Mutation checks using the measured guide case and its kinetic partner."""
import json
from pathlib import Path
import unittest

from report import LIMIT, case


class Comparison(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parent
        # The REANA control carries the two fixtures alongside the reader.
        local = (path/"steps-64").is_dir()
        trial = path/"steps-64" if local else path
        prior = path.parent/"torque" if local else path
        self.row = json.loads((trial/"guide-plus-8.txt").read_bytes())
        old = json.loads((prior/"through-64.json").read_bytes())
        self.prior = old["clocks"]["64"]["cases"]["guide-plus-8"]
        self.check_case()

    def check_case(self):
        return case(self.row, self.prior, "guide", "plus", 8, 64)

    def test_seed(self):
        self.prior["initial"] = "0"*64
        with self.assertRaisesRegex(ValueError, "different kinetic seed"):
            self.check_case()
        self.prior = None
        with self.assertRaisesRegex(ValueError, "missing kinetic partner"):
            self.check_case()

    def test_step_energy(self):
        self.row["energy"]["max_abs_step_defect"] = LIMIT
        with self.assertRaisesRegex(ValueError, "energy"):
            self.check_case()

    def test_intermediate_entropy(self):
        thermal = self.row["thermal"]
        thermal["entropy"][2] = thermal["entropy"][1]-2*LIMIT
        thermal["min_step_change"] = thermal["entropy"][2]-thermal["entropy"][1]
        with self.assertRaisesRegex(ValueError, "entropy"):
            self.check_case()

    def test_force(self):
        self.row["projection"][-1]["scale"] += .01
        with self.assertRaisesRegex(ValueError, "projected step"):
            self.check_case()

    def test_signed_spin(self):
        self.row["core"]["specific_angular_ratio"] *= -1
        with self.assertRaisesRegex(ValueError, "specific_lz"):
            self.check_case()

    def test_polar_mass(self):
        self.row["core"]["polar_outward"] = .001
        with self.assertRaisesRegex(ValueError, "volume budgets"):
            self.check_case()


if __name__ == "__main__":
    unittest.main()
