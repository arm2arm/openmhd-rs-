"""Checks of common-grid measurement arithmetic and endpoint association."""

import gzip
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from reference import pin
from review_athena_initial import COLUMNS
from review_c03_fields import analyze, ct_endpoint, difference, midplane, statistics
from review_c03_initial import BLAST
from voronoi_cartesian_remap import CHANNELS, SCHEMA


def artificial_table(n, time, cycle, magnetic_amplitude):
    lines = [f"# Athena++ data at time={time:.6e} cycle={cycle} variables=cons,p,uov",
             "# " + " ".join(COLUMNS)]
    for i, j, k in np.ndindex(n, n, n):
        b = 1 + (2 * (i % 2) - 1) * magnetic_amplitude
        row = (i, (i + 0.5) / n, j, (j + 0.5) / n, k, (k + 0.5) / n,
               2., 5. + b*b/2, 1., 0., 0., 0., 0., b, 0., 0.)
        lines.append(" ".join(f"{word:.17e}" for word in row))
    return gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0)


class C03FieldTests(unittest.TestCase):
    def write_case(self, directory):
        grid = np.empty((2, 2, 2, len(CHANNELS)))
        grid[:] = (2., 0., 0., 0., 5.5, 1., 0., 1., 0., 0.5)
        projection = directory / "grid.npz"
        np.savez_compressed(projection, fields=grid)
        summary = dict(schema=SCHEMA, time=0.02, target_n=2, target_cells=8,
                       exact_source_and_target_volume=True, channels=CHANNELS,
                       grid_sha256=pin(projection.read_bytes())["sha256"])
        (directory/"remap.json").write_text(json.dumps(summary))
        for n, amplitude in ((2, 0), (4, 1), (8, 2)):
            (directory/f"ct-n{n}.tab.gz").write_bytes(artificial_table(n, 0.02, 7, amplitude))
        return dict(fixture=BLAST, time=0.02, comparison_n=2, ct_cycles={"2": 7, "4": 7, "8": 7},
                    files={p.name: pin(p.read_bytes()) for p in directory.iterdir()})

    def test_ct_restriction_keeps_unresolved_magnetic_energy_out_of_gas(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            measured = analyze(path, self.write_case(path))
        fields = measured["common_grid"]
        self.assertEqual(fields["ct_n8"]["integrals"]["magnetic_energy"], 2.5)
        self.assertEqual(fields["ct_n8"]["resolved_spectrum"]["magnetic_energy_spectrum"], 0.5)
        self.assertEqual(fields["ct_n8"]["integrals"]["gas_energy"], 5.)
        self.assertEqual(measured["voronoi_to_finest_ct_l1"]["Etot"], 2.)
        self.assertEqual(measured["voronoi_to_finest_ct_l1"]["gas_energy"], 0.)
        self.assertEqual(measured["voronoi_to_finest_ct_l1"]["magnetic_vector"], 0.)
        self.assertEqual(measured["observed_ct_adjacent_l1"]["2_to_4"]["magnetic_energy"], 0.5)
        self.assertEqual(measured["observed_ct_adjacent_l1"]["4_to_8"]["magnetic_energy"], 1.5)
        self.assertEqual([x["max_abs_staggered_divergence"] for x in measured["native_ct"]], [0.] * 3)
        self.assertFalse(measured["physical_gate_evaluated"])

    def test_rejects_pinned_ct_table_from_another_cycle_and_unpinned_remap(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            case = self.write_case(path)
            body = artificial_table(8, 0.02, 6, 2)
            (path/"ct-n8.tab.gz").write_bytes(body)
            case["files"]["ct-n8.tab.gz"] = pin(body)
            with self.assertRaisesRegex(ValueError, "selected time and cycle"):
                analyze(path, case)
            (path/"remap.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "original file bytes: remap.json"):
                analyze(path, case)

    def test_explicit_finer_ct_ladder_keeps_the_same_comparison_grid(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            case = self.write_case(path)
            extra = "ct-n16.tab.gz"
            body = artificial_table(16, 0.02, 11, 3)
            (path/extra).write_bytes(body)
            case["ct_levels"] = [2, 4, 8, 16]
            case["ct_cycles"]["16"] = 11
            case["files"][extra] = pin(body)
            measured = analyze(path, case, include_midplanes=True)
            with gzip.open(path/extra, "rb") as compressed:
                grid, streamed = ct_endpoint(compressed, 16, 0.02, 11)
            original_grid, original = ct_endpoint(gzip.decompress(body), 16, 0.02, 11)
            np.testing.assert_array_equal(grid, original_grid)
            self.assertEqual(streamed, original)
            self.assertEqual(measured["coverage"]["target_n"], 2)
            self.assertEqual(set(measured["midplanes"]), {"voronoi", "ct_n2", "ct_n4", "ct_n8", "ct_n16"})
            self.assertEqual(measured["midplanes"]["ct_n16"]["z_interval"], [0., 1.])
            self.assertEqual(measured["midplanes"]["ct_n16"]["fields"]["dens"], [[2., 2.], [2., 2.]])
            self.assertEqual([x["n"] for x in measured["native_ct"]], [2, 4, 8, 16])
            self.assertEqual(measured["observed_ct_adjacent_l1"]["8_to_16"]["magnetic_energy"], 2.5)
            self.assertEqual(measured["voronoi_to_finest_ct_l1"]["magnetic_energy"], 4.5)
            case["ct_levels"] = [2, 4, 16]
            with self.assertRaisesRegex(ValueError, "consecutive dyadic CT levels"):
                analyze(path, case)

    def test_midplane_averages_both_central_layers_and_keeps_physical_axes(self):
        grid = np.ones((4, 4, 4, len(CHANNELS)), dtype=np.float64)
        x, y, z = np.indices(grid.shape[:3])
        grid[..., CHANNELS.index("dens")] = 100. + x + 10*y + 4*z
        blast = midplane(grid, BLAST)
        self.assertEqual(blast["z_interval"], [0.25, 0.75])
        self.assertEqual((blast["row_axis"], blast["column_axis"]), ("y", "x"))
        self.assertEqual(set(blast["fields"]), {"dens", "press", "Etot"})
        np.testing.assert_array_equal(blast["fields"]["dens"],
                                      [[106. + column + 10*row for column in range(4)] for row in range(4)])
        grid[..., CHANNELS.index("magnetic_energy")] = 1. + 2*z
        vortex = midplane(grid, "periodic-orszag-tang-v1")
        self.assertEqual(vortex["fields"], {"magnetic_energy": [[4.]*4]*4})

    def test_blast_central_inversion_uses_polar_momentum_and_axial_field(self):
        grid = np.ones((2, 2, 2, len(CHANNELS)))
        grid[..., 1:4] = 0.
        grid[0, ..., 1] = -1.
        grid[1, ..., 1] = 1.
        exact = statistics(grid, BLAST)["central_inversion_l1"]
        self.assertEqual(max(exact.values()), 0.)
        changed = grid.copy()
        changed[0, 0, 0, 8] += 4.
        self.assertEqual(statistics(changed, BLAST)["central_inversion_l1"]["magnetic_vector"], 1.)
        self.assertEqual(difference(grid, changed)["magnetic_vector"], 0.5)


if __name__ == "__main__":
    unittest.main()
