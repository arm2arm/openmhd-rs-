#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x budget
sha256sum budget
cat /sys/fs/cgroup/memory.max
echo 5b9ea66a438376ff798557aeed084dec11b75f41
echo 28965390f0791f47e90fa817dd99a75fe29c37bb3fe86a9de0f0838c9b40e022
ldd ./budget > libs; if grep -Fq "not found" libs; then exit 2; fi
./budget --list > inventory
grep -Fx 'models::graded::readiness::volume_atmosphere_budget: test' inventory
grep -Fx 'models::graded::tests::exhausting_the_site_budget_is_an_error: test' inventory
grep -Fx 'models::graded::tests::envelope_matches_an_exhaustive_search: test' inventory
grep -Fx 'models::graded::tests::boundary_between_bin_sizes_does_not_hide_conflicts: test' inventory
grep -Fx 'models::graded::readiness::thin_column_envelope: test' inventory
grep -Fx 'models::graded::readiness::sparse_envelope_unchanged: test' inventory
grep -Fx 'models::graded::readiness::floor_cannot_hide_invalid_raw_pitch: test' inventory
echo verified
