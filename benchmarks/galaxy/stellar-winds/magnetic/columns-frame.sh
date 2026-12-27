#!/bin/bash
# Frame-zero screen with gas columns continued through the atmosphere.
set -euo pipefail
export RAYON_NUM_THREADS=4 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in thermal|kinetic) ;; *) exit 2 ;; esac
chmod +x disc original
sha256sum disc original
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
test "$(cat /sys/fs/cgroup/memory.max)" = 12884901888
timeout 240 ./original "$1" 0 frames --fivefold --snapshots
cmp frames/snapshots/0000.bin frames/restart.bin
status=0
timeout 1800 ./disc --ignored --exact "models::graded::readiness::frame::columns_$1" --nocapture --test-threads=1 || status=$?
cmp frames/snapshots/0000.bin frames/restart.bin
echo 'frame unchanged'
exit "$status"
