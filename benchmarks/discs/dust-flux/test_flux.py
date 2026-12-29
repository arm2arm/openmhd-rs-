"""Analytic controls for the dust height, transport and time reductions."""

import json
import math
from pathlib import Path
import tempfile
import unittest

from reduce_flux import heights, profiles, reduce_window


def mixture(slope, contrast=0.125, boost=0):
    """Two regions of volumes 1 and 3. Gas density 2, dust mean 4+2*slope*z."""
    rows = []
    for j in range(61):
        z = (j - 30) * 6 / 61
        dust = 4 + 2 * slope * z
        a, b = dust + 3 * contrast, dust - contrast
        u, v = 4 + boost, boost
        rows.append((4, 8, a + 3*b, u + 3*v, a*u + 3*b*v))
    return rows


def write(folder, step, rows):
    path = folder / f"dust-{step:08d}.tsv"
    with path.open("w") as stream:
        print("step\ttime\tbin\tz\tvolume\tgas_mass\tdust_mass\tvolume_w\tdust_w", file=stream)
        for j, values in enumerate(rows):
            print(step, step / 10, j, (j - 30) * 6 / 61, *values, sep="\t", file=stream)
    return path


class Flux(unittest.TestCase):
    def test_heights(self):
        z = [(j - 30) * 6 / 61 for j in range(61)]
        gas = [7 * math.exp(-0.5 * (x / 0.44)**2) if abs(x) <= 1 else None for x in z]
        dust = [3 * math.exp(-0.5 * (x / (30 / 61))**2) for x in z]
        h = heights(gas, dust)
        self.assertAlmostEqual(h["Hg"], 0.44)
        self.assertAlmostEqual(h["Hd"], 30 / 61)
        self.assertAlmostEqual(h["Hd_over_Hg"], 30 / 61 / 0.44)
        # Asymmetric linear profiles require interpolation in density on each side.
        dust = [max(0, 1 - abs(x) / (1.2 if x < 0 else 0.8)) for x in z]
        h = heights(gas, dust)
        crossing = 1 - math.exp(-0.5)
        self.assertAlmostEqual(h["Hd_minus"], 1.2 * crossing)
        self.assertAlmostEqual(h["Hd_plus"], 0.8 * crossing)
        self.assertAlmostEqual(h["Hd"], crossing)
        dust[31] = None
        h = heights(gas, dust)
        self.assertIsNone(h["Hd_plus"])
        self.assertIsNone(h["Hd"])
        self.assertIsNone(h["Hd_over_Hg"])
        self.assertAlmostEqual(h["Hd_minus"], 1.2 * crossing)

    def test_signed_flux(self):
        # The fast region carries all unboosted flux, giving C = 3*contrast.
        for sign in (-1, 1):
            for boost in (0, 5):
                p = profiles(mixture(0.25, sign * 0.125, boost))
                for j in range(1, 60):
                    self.assertAlmostEqual(p["C"][j], sign * 0.375)
                    self.assertAlmostEqual(p["K"][j], 0.5)
                    self.assertAlmostEqual(p["Dz"][j], -sign * 0.75)
                for j in (0, 60):
                    self.assertIsNone(p["K"][j])
                    self.assertIsNone(p["Dz"][j])

    def test_undefined(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rows = mixture(0)
            rows[0] = (0, 0, 0, 0, 0)
            rows[10] = (4, 0, 1, 2, 0)
            rows[15] = (4, 8, 0, 2, 0)
            write(folder, 0, rows)
            report = reduce_window(folder, 0, 0)
            json.dumps(report, allow_nan=False)
            bins = report["bins"]
            self.assertEqual(bins[0]["empty"], 1)
            self.assertIsNone(bins[0]["mean"]["gas"])
            self.assertIsNone(bins[1]["mean"]["K"])
            self.assertEqual(bins[10]["gas_free"], 1)
            self.assertIsNone(bins[9]["mean"]["K"])
            self.assertEqual(bins[15]["dust_free"], 1)
            self.assertEqual(bins[30]["zero_gradient"], 1)
            self.assertIsNone(bins[30]["Dz_from_means"])
            self.assertIsNone(report["heights"]["mean"]["Hg"])
            self.assertIsNone(report["heights"]["mean"]["Hd"])

    def test_time_means(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, slope in enumerate([0.125, 0.25, 0.125], 2):
                write(folder, i, mixture(slope))
            # K = 1/4, 1/2, 1/4. The trapezoid weights are 1:2:1.
            b = reduce_window(folder, 2, 4)["bins"][30]
            self.assertAlmostEqual(b["mean"]["Dz"], -1.125)
            self.assertAlmostEqual(b["Dz_from_means"], -1)
            write(folder, 3, mixture(0))
            b = reduce_window(folder, 2, 4)["bins"][30]
            self.assertEqual(b["undefined"]["Dz"], 1)
            self.assertIsNone(b["mean"]["Dz"])
            self.assertAlmostEqual(b["Dz_from_means"], -3)

    def test_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = write(folder, 0, mixture(0.125))
            with self.assertRaises(FileNotFoundError):
                reduce_window(folder, 0, 1)
            original = path.read_text().splitlines()
            for column, bad in enumerate(["1", "0.1", "7", "0", "nan", "-1", "-1", "inf", "nan"]):
                fields = original[1].split("\t")
                fields[column] = bad
                path.write_text("\n".join([original[0], "\t".join(fields)] + original[2:]))
                with self.assertRaises(ValueError):
                    reduce_window(folder, 0, 0)
            for lines in (original[:-1], ["wrong"] + original[1:]):
                path.write_text("\n".join(lines))
                with self.assertRaises(ValueError):
                    reduce_window(folder, 0, 0)


if __name__ == "__main__":
    unittest.main()
