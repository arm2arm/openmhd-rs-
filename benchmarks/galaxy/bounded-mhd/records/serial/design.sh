#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x observations
sha256sum observations
cat /sys/fs/cgroup/memory.max
echo 7ec9f31fe00da2db794c5867c08ecca52900220b
echo 703ce24ed6efdb23267e255cd2c6d032c35bbe694daa13d53cd47d00b1856555
ldd ./observations > libs; if grep -Fq "not found" libs; then exit 2; fi
./observations --list > inventory
grep -Fx 'three_d::bounded::design::tests::scalar_corner: test' inventory
grep -Fx 'three_d::bounded::design::tests::vector_corner: test' inventory
grep -Fx 'three_d::bounded::design::tests::surplus: test' inventory
grep -Fx 'three_d::bounded::design::tests::plane: test' inventory
grep -Fx 'three_d::bounded::design::tests::thin: test' inventory
grep -Fx 'three_d::bounded::design::tests::ring_six: test' inventory
grep -Fx 'three_d::bounded::design::tests::inexact_chart: test' inventory
echo verified
