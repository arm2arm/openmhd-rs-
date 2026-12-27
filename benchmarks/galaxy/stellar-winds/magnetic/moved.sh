#!/bin/bash
# Eight steps from the accepted thermal start, with or without cell merging.
set -euo pipefail
export RAYON_NUM_THREADS=16 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in with|without) ;; *) exit 2 ;; esac
chmod +x disc original
sha256sum disc original
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
timeout 240 ./original thermal 0 frames --fivefold --snapshots
status=0
timeout 14400 ./disc --ignored --exact "models::graded::readiness::frame::moved_$1_merging" --nocapture --test-threads=1 || status=$?
echo "peak memory $(cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo unknown)"
exit "$status"
