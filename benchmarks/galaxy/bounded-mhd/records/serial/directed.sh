#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 5537a0397ee5b76190efd238cf6a25a68878cacf
echo c63f4134337be2d17ef79ee59715cdbc3db96fcbd174b0e7066e49b40d124f7a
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
grep -Fx 'three_d::bounded::qr::tests::grid_rounding: test' inventory
grep -Fx 'three_d::bounded::qr::tests::directed_roots: test' inventory
grep -Fx 'three_d::bounded::qr::tests::separate_hulls: test' inventory
grep -Fx 'three_d::bounded::qr::tests::signed_interval_products: test' inventory
echo verified
