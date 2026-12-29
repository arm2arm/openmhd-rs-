#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x budget
sha256sum budget
cat /sys/fs/cgroup/memory.max
echo 06aba4ff6bd5059b89ddc00c56ce7d5720ac9701
echo 924067b96e97a4745637b188d8c4f6c2d8bdcb3e744a43ec24e0e67643db7d56
ldd ./budget > libs; if grep -Fq "not found" libs; then exit 2; fi
./budget --list > inventory
grep -Fx 'models::graded::readiness::layered_atmosphere_budget: test' inventory
grep -Fx 'models::graded::tests::exhausting_the_site_budget_is_an_error: test' inventory
grep -Fx 'models::graded::tests::envelope_matches_an_exhaustive_search: test' inventory
grep -Fx 'models::graded::tests::boundary_between_bin_sizes_does_not_hide_conflicts: test' inventory
echo verified
