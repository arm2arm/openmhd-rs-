"""Direct archive checks for record substitution and errors in either stage."""
from copy import deepcopy
import unittest

from direct_archive import check_frame, LIMITS, SLURM, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        stage = dict(faces=3100, normal=1.e-13, rhs=1.e-9)
        rows = [dict(first=i, last=i+1, old=stage.copy(), star=stage.copy(),
                     field=0., predictor=LIMITS.copy(), corrector=LIMITS.copy(),
                     omitted=3.e-13, doubled=2.e-13) for i in range(2)]
        self.record = dict(schema="m2c-b01-direct-v1", label="standing-2", window=40,
                           job=SLURM["standing-2"], recorder="3281", source="verified",
                           hashes={"native": "raw"}, rows=rows)
        self.source = deepcopy(self.record)

    def verify(self, record):
        return summarize(check_frame(record, self.source, "verified", "standing-2"))

    def test_population_and_strict_controls(self):
        result = self.verify(self.record)
        self.assertEqual((result["stages"], result["cell_stages"], result["faces"]), (4, 2048, 12400))
        self.assertEqual(result["controls"]["omitted"]["detected"], 2)
        self.assertEqual(result["controls"]["doubled"]["detected"], 0)

    def test_wrong_input(self):
        for k, v in (("job", "0"), ("recorder", "1"), ("source", "other"), ("label", "standing-0"),
                     ("window", 39), ("rows", []), ("hashes", {}), ("extra", None)):
            with self.subTest(field=k), self.assertRaises(ValueError):
                self.verify(dict(self.record, **{k: v}))

    def test_clock_and_solve(self):
        for k, v in (("first", True), ("last", 3), ("field", 2.1e-12), ("doubled", float("nan"))):
            report = deepcopy(self.record)
            report["rows"][1][k] = v
            with self.assertRaises(ValueError):
                self.verify(report)
        for stage in ("old", "star"):
            for k, v in (("faces", 3099), ("faces", 3100.), ("normal", 2.1e-11), ("rhs", -1.)):
                report = deepcopy(self.record)
                report["rows"][0][stage][k] = v
                with self.assertRaises(ValueError):
                    self.verify(report)

    def test_magnetic_state(self):
        for stage in ("predictor", "corrector"):
            for k, limit in LIMITS.items():
                for v in (1.01*limit, float("inf"), False):
                    report = deepcopy(self.record)
                    report["rows"][0][stage][k] = v
                    with self.assertRaises(ValueError):
                        self.verify(report)


if __name__ == "__main__":
    unittest.main()
