#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 0539e31fd8e44ac2d15d7d063fc9d77cf46d84c2
echo 48f49224892dc19c34c5c74c2d62aa7b68dd53435d1b2891e748606286843407
ldd ./observations > libs; if grep -Fq "not found" libs; then exit 2; fi
./observations --list > inventory
grep -Fx 'two_rings: test' inventory
grep -Fx 'four_rings: test' inventory
grep -Fx 'six_rings: test' inventory
grep -Fx 'radius_is_not_a_traversal_cut: test' inventory
grep -Fx 'capacity_keeps_the_complete_diagnostic: test' inventory
grep -Fx 'target_planes_and_corner_basis: test' inventory
grep -Fx 'opposites_and_diameter: test' inventory
grep -Fx 'bad_graph_and_domain: test' inventory
echo verified
