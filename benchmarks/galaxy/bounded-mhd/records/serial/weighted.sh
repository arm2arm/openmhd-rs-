#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 6c5f361a58b237c982628085f0961a67a6e57553
echo 596147f46a4ff14da179e8483688af815b2cfaf488e53d43a873fbbc3614f8a2
ldd ./observations > libs; if grep -Fq "not found" libs; then exit 2; fi
./observations --list > inventory
grep -Fx 'three_d::bounded::qr::tests::identity_and_completion: test' inventory
grep -Fx 'three_d::bounded::qr::tests::tiny: test' inventory
grep -Fx 'three_d::bounded::qr::tests::condition: test' inventory
grep -Fx 'three_d::bounded::qr::tests::rank_ratio: test' inventory
grep -Fx 'three_d::bounded::qr::tests::scaled_fit: test' inventory
grep -Fx 'three_d::bounded::qr::tests::repivot: test' inventory
grep -Fx 'three_d::bounded::qr::tests::zero_scale_and_rank: test' inventory
grep -Fx 'three_d::bounded::qr::tests::decision_edges: test' inventory
grep -Fx 'three_d::bounded::qr::tests::unsupported_inputs: test' inventory
grep -Fx 'three_d::bounded::design::tests::quotient_rounding: test' inventory
grep -Fx 'three_d::bounded::design::tests::scalar_map: test' inventory
grep -Fx 'three_d::bounded::design::tests::vector_map: test' inventory
grep -Fx 'three_d::bounded::design::tests::interior_map: test' inventory
grep -Fx 'three_d::bounded::design::tests::deficient_map: test' inventory
grep -Fx 'three_d::bounded::design::tests::thin_map: test' inventory
echo verified
