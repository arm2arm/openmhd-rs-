"""Check source identity, stage completeness and independent error thresholds."""
from copy import deepcopy
import unittest

from flux_archive import BOUNDS, check_frame, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        stage = dict(**BOUNDS, omit_normal=1., omit_auxiliary=1., pure_hll=0.,
                     fixed_volume=0., faces=3000, unresolved=30)
        clock = dict(first=0, last=9)
        self.flux = dict(label="standing-1", job="3308", reference="abc", screen="def",
                         schema="m2c-b01-flux-v1", rows=[dict(**clock, old=stage.copy(), star=stage.copy())])
        self.screen = dict(self.flux, job="3293", schema="m2c-b01-screen-v1", rows=[clock])
        counts = dict(incidences=6000, unresolved=60)
        self.donor = dict(reference="abc", rows=[dict(**clock, old=counts, star=counts)])

    def verify(self, report):
        return summarize(check_frame(report, self.screen, self.donor, "standing-1"))

    def test_equal_and_opposite_counts(self):
        out = self.verify(self.flux)
        self.assertEqual((out["faces"], out["unresolved"]), (6000, 60))
        self.assertEqual(out["sensitive_stages"], dict(omit_normal=2, omit_auxiliary=2, pure_hll=0, fixed_volume=0))

    def test_clock_and_source_identity(self):
        for k, v in (("job", "3309"), ("label", "standing-0"), ("rows", []),
                     ("screen", "changed"), ("reference", "other")):
            with self.assertRaises(ValueError):
                self.verify(dict(self.flux, **{k: v}))
        for key, value in (("first", False), ("last", 5), ("old", {})):
            record = deepcopy(self.flux)
            record["rows"][0][key] = value
            with self.assertRaises(ValueError):
                self.verify(record)

    def test_coverage_and_bounds(self):
        for key, value in (("faces", 2999), ("unresolved", 30.), ("unresolved", 29),
                           ("emf", 3.e-12), ("target", 2.1e-11), ("conservation", 3.e-12),
                           ("fixed_volume", -1.), ("omit_normal", float("inf")), ("pure_hll", float("nan"))):
            record = deepcopy(self.flux)
            record["rows"][0]["star"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(record)


if __name__ == "__main__":
    unittest.main()
