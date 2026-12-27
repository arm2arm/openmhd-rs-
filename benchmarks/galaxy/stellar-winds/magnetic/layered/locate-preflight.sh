#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1
echo 9ccb726d23ed95dd2c1b0e2730651bbf4b4203c9
echo d11abb89c8f15fb7fe804324b29229d041334cf222f4e7f6b855021eed9c6e6d
bash -n runner
sha256sum original runner magnetic_start galaxy_sim
chmod +x original
ldd ./original > libs; if grep -Fq "not found" libs; then exit 2; fi
chmod +x magnetic_start
ldd ./magnetic_start > libs; if grep -Fq "not found" libs; then exit 2; fi
chmod +x galaxy_sim
ldd ./galaxy_sim > libs; if grep -Fq "not found" libs; then exit 2; fi
./magnetic_start --list > inventory
grep -Fx 'quadratic_curl_on_irregular_points: test' inventory
grep -Fx 'a_planar_stencil_cannot_determine_the_curl: test' inventory
grep -Fx 'linear_divergence_interior: test' inventory
./galaxy_sim --list > inventory
grep -Fx 'models::graded::tests::exhausting_the_site_budget_is_an_error: test' inventory
grep -Fx 'models::graded::tests::envelope_matches_an_exhaustive_search: test' inventory
grep -Fx 'models::graded::tests::boundary_between_bin_sizes_does_not_hide_conflicts: test' inventory
grep -Fx 'models::graded::readiness::thin_column_envelope: test' inventory
grep -Fx 'models::graded::readiness::sparse_envelope_unchanged: test' inventory
grep -Fx 'models::graded::readiness::floor_cannot_hide_invalid_raw_pitch: test' inventory
grep -Fx 'models::layered::tests::inner_buffer_has_twenty_eight_positive_slabs: test' inventory
grep -Fx 'models::layered::tests::fractional_edge_does_not_create_a_sliver: test' inventory
grep -Fx 'models::layered::tests::exact_cost_or_rejection_before_sampling: test' inventory
grep -Fx 'magnetic::resolution::locations::bin_edges: test' inventory
grep -Fx 'magnetic::resolution::locations::count_boundaries: test' inventory
grep -Fx 'models::graded::readiness::frame::locate: test' inventory
echo verified
