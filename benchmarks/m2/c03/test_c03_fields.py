"""Checks of common-grid measurement arithmetic and endpoint association."""

from copy import deepcopy
import gzip
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from reference import pin
from review_athena_initial import COLUMNS
from review_c03_accuracy import FIELDS, REGISTRATION_SCHEMA, apply_accuracy, read_reference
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

    def registered_measurement(self, fixture):
        registration = json.loads(Path(__file__).with_name("reference_accuracy_v1.json").read_bytes())
        reference = registration["fixtures"][fixture]
        case = dict(fixture=fixture, time=reference["time"], comparison_n=16, ct_levels=[32, 64, 128],
                    ct_cycles={str(row["n"]): row["cycle"] for row in reference["spatial"]},
                    files={f"ct-n{row['n']}.tab.gz": row["compressed_table"] for row in reference["spatial"]})
        norms = dict.fromkeys(FIELDS, 0.)
        cold = dict(resolved_spectrum=dict(magnetic_energy_by_shell=[1.] + [0.] * 14))
        measured = dict(origin=case,
                        coverage=dict(source_n=64, source_cells=64**3, fixture=fixture,
                                      normalized_conserved_error=[0.] * 5, exact_source_and_target_volume=True),
                        observed_ct_adjacent_l1=deepcopy(reference["spatial_l1"]), voronoi_to_finest_ct_l1=norms,
                        common_grid={"ct_n128": deepcopy(cold), "voronoi": deepcopy(cold)})
        if fixture == BLAST:
            measured["common_grid"]["voronoi"]["central_inversion_l1"] = norms.copy()
        return registration, reference, measured

    def test_accuracy_binds_case_to_frozen_ct_cycles_and_files(self):
        for fixture in (BLAST, "periodic-orszag-tang-v1"):
            with self.subTest(fixture=fixture):
                registration, reference, measured = self.registered_measurement(fixture)
                case = measured["origin"]
                self.assertEqual(read_reference(case, registration), reference)
                altered = deepcopy(case)
                altered["ct_cycles"]["128"] += 1
                with self.assertRaisesRegex(ValueError, "exact registered CT endpoint cycles and bytes"):
                    read_reference(altered, registration)
                altered = deepcopy(case)
                altered["files"]["ct-n128.tab.gz"] = case["files"]["ct-n64.tab.gz"]
                with self.assertRaisesRegex(ValueError, "exact registered CT endpoint cycles and bytes"):
                    read_reference(altered, registration)
                measured["coverage"]["fixture"] = "different-fixture"
                with self.assertRaisesRegex(ValueError, "registered candidate resolution and fixture"):
                    apply_accuracy(measured, registration, reference)

    def test_reference_accuracy_limits_are_inclusive_and_use_the_measured_ct_differences(self):
        registration, reference, measured = self.registered_measurement("periodic-orszag-tang-v1")
        maximum = reference["spatial_l1"]["64_to_128"]["press"] + reference["half_cfl_l1"]["press"]
        measured["voronoi_to_finest_ct_l1"]["press"] = maximum
        passed = apply_accuracy(measured, registration, reference)
        self.assertTrue(passed["passed"])
        self.assertEqual(passed["fields"]["limits"]["press"], maximum)
        measured["voronoi_to_finest_ct_l1"]["press"] = math.nextafter(maximum, math.inf)
        missed = apply_accuracy(measured, registration, reference)
        self.assertFalse(missed["passed"])
        self.assertFalse(missed["fields"]["checks"]["press"])
        self.assertTrue(missed["spectrum"]["passed"])
        measured["observed_ct_adjacent_l1"]["64_to_128"]["press"] *= 2.
        with self.assertRaisesRegex(ValueError, "reproduced CT reference refinement differences"):
            apply_accuracy(measured, registration, reference)

    def test_spectral_and_blast_inversion_checks_use_distinct_limits(self):
        registration, reference, measured = self.registered_measurement(BLAST)
        qualified = apply_accuracy(measured, registration, reference)
        self.assertTrue(qualified["passed"])
        candidate = measured["common_grid"]["voronoi"]
        candidate["resolved_spectrum"]["magnetic_energy_by_shell"][3] = 2 * qualified["spectrum"]["limit"]
        rejected = apply_accuracy(measured, registration, reference)
        self.assertFalse(rejected["spectrum"]["passed"])
        self.assertFalse(rejected["passed"])
        self.assertTrue(all(rejected["fields"]["checks"].values()))
        candidate["resolved_spectrum"]["magnetic_energy_by_shell"][3] = 0.
        candidate["central_inversion_l1"]["mom1"] = 2 * qualified["blast_inversion"]["limits"]["mom1"]
        rejected = apply_accuracy(measured, registration, reference)
        self.assertFalse(rejected["blast_inversion"]["checks"]["mom1"])
        self.assertFalse(rejected["passed"])
        self.assertTrue(rejected["spectrum"]["passed"])

    def test_optional_accuracy_uses_projected_cells_keeps_full_physical_status_separate(self):
        # A small exact-grid control exercises the full optional analysis route.
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            case = self.write_case(path)
            case["ct_levels"] = [2, 4, 8]
            remap = json.loads((path / "remap.json").read_bytes())
            remap.update(fixture=BLAST, source_n=2, source_cells=8, normalized_conserved_error=[0.] * 5)
            (path / "remap.json").write_text(json.dumps(remap))
            case["files"]["remap.json"] = pin((path / "remap.json").read_bytes())
            original = analyze(path, case)
            original_differences = original["observed_ct_adjacent_l1"]
            registration = dict(schema=REGISTRATION_SCHEMA, comparison_n=2, candidate_n=2, ct_levels=[2, 4, 8],
                                fixtures={BLAST: dict(time=case["time"],
                                    spatial=[dict(n=n, cycle=case["ct_cycles"][str(n)],
                                                  compressed_table=case["files"][f"ct-n{n}.tab.gz"])
                                             for n in case["ct_levels"]],
                                    spatial_l1=original_differences, half_cfl_l1=original_differences["2_to_4"],
                                    spatial_spectral_l1=0., half_cfl_spectral_l1=0.,
                                    finest_inversion_l1=dict.fromkeys(FIELDS, 0.))})
            opted_in = analyze(path, case, accuracy_registration=registration)
        self.assertNotIn("reference_accuracy", original)
        self.assertTrue(opted_in["reference_accuracy"]["passed"])
        self.assertFalse(opted_in["physical_gate_evaluated"])


if __name__ == "__main__":
    unittest.main()
