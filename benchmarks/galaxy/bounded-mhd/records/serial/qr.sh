#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 6a0096121050be9e517b44d387ffe4d9c16a6d3e
echo 8f80878569087d26d2b0f76cc93b822d07e0ab84c7c5a0b1d5ccebd49494216f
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
echo verified
