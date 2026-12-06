"""Controls for the signed lifted arithmetic in the S9 replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reduce_nonconstant_gauge import pin
from review_gauge_origins import origin_steps, paired_data


ORIGINS = (
    (0., 0., 0., 0., 0., 0.),
    (0.25, 0.75, 0.125, 0., -1., 0.),
    (0.50, 0.50, 0.250, 0., -1., 0.),
    (0.75, 0.25, 0.375, 0., -1., 0.),
    (0., 0., 0.5, 1., -1., 0.),
)
PREDICTED = (
    (0.375, 0.625, 0.25, 0., -1., 0.),
    (0.625, 0.375, 0.375, 0., -1., 0.),
    (0.875, 0.125, 0.5, 0., -1., 0.),
    (0.125, 0.875, 0.625, 1., -2., 0.),
)


def fixture():
    # dt=1/128. Across the four steps the predictor uses (48,-48,32)
    # and the corrector averages it with (16,-16,0).
    return [(float(i), *old, *predicted, *final,
             48., -48., 32., 48., 48., 32., 16., -16., 0., 16., 16., 0.)
            for i, (old, predicted, final) in enumerate(zip(ORIGINS, PREDICTED, ORIGINS[1:]))]


class GaugeOriginReviewTests(unittest.TestCase):
    def test_exact_predictor_and_corrector_with_both_winding_signs(self):
        result = origin_steps(fixture(), 1, ORIGINS[-1])
        self.assertEqual(result["maximum_residual"], [0., 0.])
        self.assertEqual(result["steps"], 4)

    def test_duplicate_translation_exceeds_roundoff(self):
        rows = fixture()
        first = list(rows[0])
        first[7] = 0.75
        rows[0] = tuple(first)
        with self.assertRaisesRegex(ValueError, "exceeds the roundoff bound"):
            origin_steps(rows, 1, ORIGINS[-1])

    def test_lost_winding_and_incorrect_terminal_origin(self):
        rows = fixture()
        first = list(rows[0])
        first[11] = 0.
        rows[0] = tuple(first)
        with self.assertRaisesRegex(ValueError, "exceeds the roundoff bound"):
            origin_steps(rows, 1, ORIGINS[-1])
        with self.assertRaisesRegex(ValueError, "terminal gauge receipt"):
            origin_steps(fixture(), 1, ORIGINS[-2])

    def test_raw_trace_accepts_only_added_origin_records(self):
        raw = b"INITIAL bytes\nORIGIN 0 1 2\nFINAL bytes\n"
        with TemporaryDirectory() as root:
            path = Path(root) / "stdout.raw"
            path.write_bytes(raw)
            self.assertEqual(paired_data(path, pin(b"INITIAL bytes\nFINAL bytes\n"), pin(raw)),
                             [(0., 1., 2.)])
            with self.assertRaisesRegex(ValueError, "byte-identical original native trace"):
                paired_data(path, pin(b"INITIAL bytes\nFINAL changed\n"), pin(raw))


if __name__ == "__main__":
    unittest.main()
