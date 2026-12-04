import math
import unittest

import numpy as np

from review_matched_box import (
    compare_halo_bins, compare_power, fourier, friends, halo_catalog, independent_modes, review_selection,
)


class MatchedBoxReviewTests(unittest.TestCase):
    def test_exact_weighted_modes_and_translation_phase(self):
        points = np.array([[0., 0., 0.], [.5, 0., 0.]])
        masses = np.array([1., 3.])
        modes = np.array([[1, 0, 0], [2, 0, 0], [0, 1, 0]])
        observed = fourier(points, masses, 1.0, modes)
        np.testing.assert_allclose(observed, [-.5, 1., 1.], rtol=0.0, atol=1e-14)
        translated = fourier(points + [.25, 0., 0.], masses, 1.0, modes)
        np.testing.assert_allclose(translated, [.5j, -1., 1.], rtol=0.0, atol=1e-14)

    def test_registered_mode_shell_counts_and_conjugate_exclusion(self):
        bands = independent_modes([1, 2, 4, 6, 8])
        self.assertEqual(list(map(len, bands)), [13, 112, 322, 607])
        catalog = {tuple(row) for band in bands for row in band.tolist()}
        self.assertEqual(len(catalog), 1054)
        self.assertFalse(any(tuple(-x for x in row) in catalog for row in catalog))
        self.assertIn((8, 0, 0), {tuple(row) for row in bands[-1].tolist()})
        self.assertNotIn((8, 1, 0), catalog)

    def test_power_match_still_detects_a_phase_reversal(self):
        reference = np.array([1+.1j, .7-.7j])
        limits = dict(relative_power_limit=.05, coherence_min=.98)
        policy = dict(min_independent_modes=2, min_reference_to_poisson_ratio=4.0)
        same = compare_power(reference, reference, 1.0, .1, policy, limits)
        reverse = compare_power(-reference, reference, 1.0, .1, policy, limits)
        self.assertTrue(same["passed"])
        self.assertEqual(reverse["relative_difference"], 0.0)
        self.assertAlmostEqual(reverse["coherence"], -1.0)
        self.assertTrue(reverse["resolved"])
        self.assertFalse(reverse["passed"])

    def test_equal_but_low_signal_power_is_unresolved(self):
        small = np.array([.01j, .1+0j])
        result = compare_power(small, small, 1.0, .1, dict(min_independent_modes=2,
                               min_reference_to_poisson_ratio=4.0), dict(relative_power_limit=.05, coherence_min=.98))
        self.assertEqual(result["relative_difference"], 0.0)
        self.assertFalse(result["resolved"])
        self.assertFalse(result["passed"])

    def test_periodic_fof_counts_transitive_groups_and_mass(self):
        points = np.array([[.98, 0., 0.], [.03, 0., 0.], [.085, 0., 0.], [.5, .5, .5]])
        groups, linking = friends(points, np.array([2., 3., 5., 7.]), np.array([9, 8, 7, 6], dtype=np.uint64), 1.0, .11)
        self.assertLess(linking, .105)
        self.assertEqual(groups, [dict(leader=7, particles=3, mass=10.), dict(leader=6, particles=1, mass=7.)])
        self.assertEqual(sum(row["mass"] for row in groups), 17.0)
        catalog = halo_catalog(groups, linking, 1.0, [3, 4, 5])
        self.assertEqual(catalog["bins"]["3"]["groups"], 1)
        self.assertEqual(catalog["bins"]["4"]["groups"], 0)
        self.assertAlmostEqual(catalog["bins"]["3"]["density_per_log_mass"], 1.0/math.log(4.0/3.0))

    def test_halo_comparison_requires_resolved_counts_and_count_agreement(self):
        protocol = dict(particles=32768, selections={"rust128-half": {"mesh": 128}}, haloes=dict(
            required_bin_lower_edges=[128, 256], min_reference_groups_per_bin=20,
            min_radius_in_fine_mesh_cells=2.0, count_relative_tolerance=.15))
        equal = dict(bins={"128": {"groups": 12}, "256": {"groups": 25}})
        different = dict(bins={"128": {"groups": 12}, "256": {"groups": 17}})
        same = compare_halo_bins(equal, equal, protocol)
        self.assertGreater(same["128"]["radius_in_fine_mesh_cells"], 2.0)
        self.assertFalse(same["128"]["resolved"])
        self.assertFalse(same["128"]["passed"])
        self.assertTrue(same["256"]["passed"])
        changed = compare_halo_bins(different, equal, protocol)
        self.assertEqual(changed["256"]["count_limit"], 5.0)
        self.assertFalse(changed["256"]["passed"])

    def test_refinement_scope_retains_original_rust_pairs_and_limits(self):
        pairs = {
            "rust_time": dict(candidate="rust128", reference="rust128-half", relative_power_limit=.01),
            "matched": dict(candidate="rust128-half", reference="gadget-force", relative_power_limit=.05),
        }
        protocol = dict(selections={"rust128": {"engine": "rust"}, "rust128-half": {"engine": "rust"},
                                    "gadget-force": {"engine": "gadget"}}, power={"comparisons": pairs})
        selections, measured = review_selection(protocol, "rust-refinement")
        self.assertEqual(list(selections), ["rust128", "rust128-half"])
        self.assertEqual(measured, {"rust_time": pairs["rust_time"]})
        self.assertEqual(review_selection(protocol, "matched"), (protocol["selections"], pairs))
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            review_selection(protocol, "unregistered")


if __name__ == "__main__":
    unittest.main()
