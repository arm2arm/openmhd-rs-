#!/bin/bash
# Locate the errors on a single copy of the rejected sample.
set -euo pipefail
export RAYON_NUM_THREADS=4 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
test "$#" = 1 && test "$1" = thermal || exit 2
chmod +x disc original
sha256sum disc original
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
test "$(cat /sys/fs/cgroup/memory.max)" = 12884901888
timeout 240 ./original thermal 0 frames --fivefold --snapshots
cmp frames/snapshots/0000.bin frames/restart.bin
status=0
timeout 1800 ./disc --ignored --exact models::graded::readiness::frame::locate --nocapture --test-threads=1 || status=$?
cmp frames/snapshots/0000.bin frames/restart.bin
echo 'frame unchanged'
exit "$status"
