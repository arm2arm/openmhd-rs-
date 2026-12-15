"""Check moving-curl record alignment, geometric continuity and error bounds."""
from copy import deepcopy
import unittest

from moving_archive import BOUNDS, check_frame, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        stage = dict(**BOUNDS, fixed_fit=1., fixed_surface=2.e-12, fixed_volume=0.,
                     faces=3000, edges=10000, zero_edges=1, multiple=5)
        rows = [dict(first=i, last=i+1, old=stage.copy(), star=stage.copy()) for i in range(2)]
        self.record = dict(label="standing-1", job="3342", reference="abc", screen="def",
                           schema="m2c-b01-moving-v1", rows=rows)
        self.flux = dict(self.record, schema="m2c-b01-flux-v1", job="3308", rows=deepcopy(rows))

    def verify(self, report):
        return summarize(check_frame(report, self.flux, "standing-1"))

    def test_inventory(self):
        out = self.verify(self.record)
        self.assertEqual((out["faces"], out["edges"], out["zero_edges"], out["multiple"]),
                         (12000, 40000, 4, 20))
        self.assertEqual(out["sensitive_stages"], dict(fixed_fit=4, fixed_surface=0, fixed_volume=0))

    def test_repeated_geometry(self):
        for key, value in (("edges", 10001), ("zero_edges", 0), ("multiple", 1),
                           ("closure", 0.), ("miss", 0.)):
            record = deepcopy(self.record)
            record["rows"][0]["star"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(record)

    def test_clock_and_source_identity(self):
        for k, v in (("job", "3343"), ("label", "standing-0"), ("rows", []),
                     ("screen", "changed"), ("reference", "other")):
            with self.assertRaises(ValueError):
                self.verify(dict(self.record, **{k: v}))
        for key, value in (("first", False), ("last", 5), ("old", {})):
            record = deepcopy(self.record)
            record["rows"][0][key] = value
            with self.assertRaises(ValueError):
                self.verify(record)

    def test_coverage_and_bounds(self):
        for key, value in (("faces", 2999), ("edges", 8999), ("edges", 1.e4),
                           ("zero_edges", -1), ("multiple", 10001), ("miss", 2.1e-13),
                           ("field", 3.e-12), ("rate", 3.e-12), ("mean", 3.e-12), ("closure", 3.e-12),
                           ("fixed_volume", -1.), ("fixed_fit", float("inf")), ("fixed_surface", float("nan"))):
            record = deepcopy(self.record)
            record["rows"][1]["star"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(record)


if __name__ == "__main__":
    unittest.main()
