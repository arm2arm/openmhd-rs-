#!/bin/bash
# Non-evolving owner census. Each mode consumes its own original snapshot.
set -euo pipefail
case "${2:-16}" in
    4|16) export RAYON_NUM_THREADS="${2:-16}" ;;
    *) exit 2 ;;
esac
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in
    thermal|kinetic) ;;
    *) exit 2 ;;
esac
chmod +x disc original
sha256sum disc original
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
timeout 240 ./original "$1" 0 frames --fivefold --snapshots
cmp frames/snapshots/0000.bin frames/restart.bin
status=0
timeout 300 ./disc magnetic-support "$1" frames/restart.bin || status=$?
cmp frames/snapshots/0000.bin frames/restart.bin
echo 'frame unchanged'
exit "$status"
