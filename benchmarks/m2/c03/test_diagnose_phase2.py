"""Small checks of the Phase 2 diagnosis helpers (synthetic data, no campaign data)."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from diagnose_phase2 import CHANNELS, FIELDS, REGIONS, blast, classify, vortex


def ambient(n=8):
    grid = np.zeros((n, n, n, len(CHANNELS)))
    grid[..., CHANNELS.index("dens")] = 1.0
    grid[..., CHANNELS.index("press")] = 1.0
    grid[..., CHANNELS.index("Bcc1")] = 10.0
    grid[..., CHANNELS.index("magnetic_energy")] = 50.0
    return grid


class Phase2Diagnosis(unittest.TestCase):
    def test_regions_partition_the_grid(self):
        grid = ambient()
        grid[3:5, 3:5, 3:5, CHANNELS.index("press")] = 30.0
        grid[1, :, :, CHANNELS.index("dens")] = 1.5
        masks = classify(grid)
        self.assertEqual(masks["cavity"].sum(), 8)
        self.assertEqual(masks["front"].sum(), 64)
        total = sum(m.astype(int) for m in masks.values())
        self.assertTrue(np.all(total == 1))

    def test_regional_errors_add_up_and_a_continued_trend_is_detected(self):
        rng = np.random.default_rng(7)
        c128 = ambient()
        c128[3:5, 3:5, 3:5, CHANNELS.index("press")] = 30.0
        c64 = c128 + 0.01 * rng.normal(size=c128.shape)
        c32 = c64 + 0.02 * rng.normal(size=c128.shape)
        voronoi = c128 + 1.5 * (c128 - c64)  # 1.5 more CT refinement steps beyond CT128
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "blast.npz"
            np.savez(path, voronoi=voronoi, ct32=c32, ct64=c64, ct128=c128)
            out = blast(path)
        for name in FIELDS:
            row = out["fields"][name]
            parts = sum(row["regions"][r]["voronoi_ct128"] for r in REGIONS)
            self.assertAlmostEqual(parts, row["voronoi_ct128"], places=12)
            if name != "magnetic_vector":
                self.assertAlmostEqual(row["trend_correlation"], 1.0, places=12)
                self.assertAlmostEqual(row["trend_coefficient"], 1.5, places=12)
        self.assertAlmostEqual(out["fields"]["dens"]["voronoi_ct128"] / out["fields"]["dens"]["ct64_ct128"], 1.5, places=12)

    def test_rigid_departure_is_located(self):
        steps = np.arange(1, 101)
        t = steps * 1e-3
        fixed = np.column_stack([steps, t, np.full(100, .1), .05 - 1e-4 * steps, np.full(100, 1.7)])
        rigid = fixed.copy()
        rigid[80:, 3] -= 2e-3 * np.arange(1, 21)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for key in ("n16-fixed", "n32-fixed", "n64-fixed"):
                np.savetxt(folder / f"history-vortex-{key}.txt", fixed)
            np.savetxt(folder / "history-vortex-n64-rigid.txt", rigid[:95])
            out = vortex(folder)
        departure = out["rigid_departure"]
        self.assertEqual(departure["relative_pressure_departure"]["0.01"]["step"], 81)
        self.assertAlmostEqual(departure["rigid_decline_per_step"], 2.1e-3, places=12)
        self.assertAlmostEqual(departure["fixed_decline_per_step"], 1e-4, places=12)
        self.assertEqual(out["runs"]["n64-rigid"]["last_step"], 95)


if __name__ == "__main__":
    unittest.main()
