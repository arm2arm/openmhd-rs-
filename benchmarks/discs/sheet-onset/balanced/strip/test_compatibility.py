"""One independent synthetic control per REANA workflow."""
import math
import unittest

import compatibility as c


def cell(density=1., px=0.):
    return [density, px, 0., 0., 2.]


def samples():
    return [dict(t=i/64, variance=1., variance_y=0., density=1.) for i in range(1153)]


class Compatibility(unittest.TestCase):
    def test_exact_contact(self):
        # 2e-8 is not representable. Check binary64 values on each side.
        self.assertIsNone(c.separated([0., math.nextafter(2e-8, 0.)]))
        self.assertGreater(c.separated([0., 2e-8])["gap"], 0.)
        self.assertIsNone(c.separated([0., -1e-8, 0.]))

    def test_scaled_intervals(self):
        for sign in (-1, 1):
            self.assertIsNone(c.separated([100.*sign, (100.+1.9e-6)*sign]))
            pair = c.separated([(100.+2.1e-6)*sign, 100.*sign, 100.*sign])
            self.assertGreater(pair["required_tolerance"], 1e-8)
            self.assertEqual(pair["high_copy"], int(sign == -1))

    def test_row_index_and_area(self):
        cells = [cell() for _ in range(64)]
        cells[5*8+3] = cell(px=1.5e-8)
        self.assertFalse(c.screen(cells, 8, 4, 1.)["excluded"])
        result = c.screen(cells, 8, 4, .25)
        self.assertEqual(result["disjoint"], 1)
        w = result["fields"]["px"]["worst"]
        self.assertEqual((w["x"], w["lane"], w["low_row"], w["high_row"]), (3, 1, 1, 5))
        self.assertEqual(result["transverse_rms"], 0.)

    def test_distinct_azimuthal_lanes(self):
        cells = [cell(1.+(-1)**j*.125) for j in range(8) for _ in range(8)]
        result = c.screen(cells, 8, 4, 1.)
        self.assertEqual(result["disjoint"], 0)
        self.assertEqual(result["transverse_rms"], .125)
        self.assertTrue(result["rms_excluded"])
        self.assertAlmostEqual(result["rms_bound"], 1e-8*(1+math.sqrt((1+1.125**2)/2)), 20)

    def test_column_projection(self):
        cells = [cell(i+1.) for _ in range(8) for i in range(8)]
        self.assertFalse(c.screen(cells, 8, 4, 1.)["excluded"])
        cells[0] = cell(1.+3e-8)
        result = c.screen(cells, 8, 4, 1.)
        self.assertTrue(result["excluded"])
        self.assertFalse(result["rms_excluded"])
        self.assertEqual(result["fields"]["density"]["disjoint"], 1)

    def test_invalid_inputs(self):
        cells = [cell() for _ in range(64)]
        for n, ny, area in ((8, 3, 1.), (8, 4, 0.), (8, 8, 1.), (16, 4, 1.)):
            self.assertRaises(ValueError, c.screen, cells, n, ny, area)
        for invalid in (cell(0.), cell(px=math.nan), cell(px=math.inf), [1., 0.]):
            self.assertRaises(ValueError, c.screen, [invalid, *cells[1:]], 8, 4, 1.)

    def test_first_sample_and_full_coverage(self):
        rows = samples()
        self.assertIsNone(c.timing(rows))
        rows[777]["variance_y"] = 1e-15
        self.assertEqual(c.timing(rows)["t"], 777/64)
        self.assertRaises(ValueError, c.timing, rows[:-1])
        rows[-1]["t"] = 0.
        self.assertRaises(ValueError, c.timing, rows)


if __name__ == "__main__":
    unittest.main()
