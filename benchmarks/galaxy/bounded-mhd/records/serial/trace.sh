#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 21e425e5b7219b8d55b81b05ea64b0ef7dab44fc
echo 2e4d9e46911055dd0d9c10d24e918e1c7534442022b93671c7d2c47d85a4769f
ldd ./observations > libs; if grep -Fq "not found" libs; then exit 2; fi
./observations --list > inventory
grep -Fx 'three_d::bounded::trace::tests::direct_dependencies: test' inventory
grep -Fx 'three_d::bounded::trace::tests::tiny_pivot: test' inventory
grep -Fx 'three_d::bounded::trace::tests::vector_wall: test' inventory
grep -Fx 'three_d::bounded::trace::tests::scalar_edge: test' inventory
grep -Fx 'three_d::bounded::trace::tests::scalar_corner: test' inventory
grep -Fx 'three_d::bounded::trace::tests::vector_corner: test' inventory
grep -Fx 'three_d::bounded::trace::tests::interior_and_bad_inputs: test' inventory
echo verified
