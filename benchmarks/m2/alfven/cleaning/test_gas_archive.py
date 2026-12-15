"""Damage gas records without altering the magnetic history or accepted clock."""
from copy import deepcopy
import unittest

from direct_archive import LIMITS
from gas_archive import JOBS, summary, verify


class GasChecks(unittest.TestCase):
    def setUp(self):
        stage = dict(faces=3100, normal=1.e-13, rhs=1.e-9)
        check = dict(closure=1.e-12, imbalance=2.e-12, errors=[5.e-14]*5,
                     omit_sweep=5.e-14, hll=2.e-10)
        label = "standing-0"
        self.record = dict(schema="m2c-b01-coupled-v1", job=JOBS[label], window=40,
                           recorder="3283", label=label, source="reference", hashes={"a": "x"},
                           rows=[dict(first=0, last=1, old=stage.copy(), star=stage.copy(), field=0.,
                                      predictor=LIMITS.copy(), corrector=LIMITS.copy(), omitted=0.,
                                      doubled=0., gas=[deepcopy(check), deepcopy(check)])])
        self.prior = deepcopy(self.record)
        self.prior["rows"][0].pop("gas")

    def read(self, record):
        return summary(verify(record, self.prior, "standing-0"))

    def test_strict_controls(self):
        result = self.read(self.record)
        self.assertEqual(result["gas"]["predictor"]["controls"]["omit_sweep"]["insensitive"], 1)
        self.assertEqual(result["gas"]["corrector"]["controls"]["hll"]["detected"], 1)
        self.assertEqual(result["gas"]["predictor"]["maxima"]["energy"], 5.e-14)

    def test_magnetic_and_clock(self):
        for key, value in (("job", "3825"), ("source", "changed"), ("schema", "m2c-b01-direct-v1")):
            with self.assertRaises(ValueError):
                self.read(dict(self.record, **{key: value}))
        for key, value in (("last", 2), ("gas", []), ("predictor", dict(LIMITS, scalar=2.1e-13))):
            data = deepcopy(self.record)
            data["rows"][0][key] = value
            with self.assertRaises(ValueError):
                self.read(data)

    def test_wrong_gas(self):
        for i in range(2):
            for key, value in (("errors", [0.]*4), ("errors", [0.]*4+[6.e-14]), ("closure", 1.1e-12),
                               ("imbalance", 2.1e-12), ("hll", float("nan")), ("omit_sweep", False)):
                data = deepcopy(self.record)
                data["rows"][0]["gas"][i][key] = value
                with self.assertRaises(ValueError):
                    self.read(data)


if __name__ == "__main__":
    unittest.main()
