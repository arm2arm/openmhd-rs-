#!/bin/bash
# One fresh REANA workflow per feedback mode. "original" is the pinned
# fivefold binary. "disc" is the magnetic-resolution build.
set -euo pipefail
export RAYON_NUM_THREADS=16 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in
    thermal) field=4276c0ade40c57101b4dfb7fd7e9607304b7d87a4f40a8f523e0e35ed2eac11c ;;
    kinetic) field=7ba1b12014527bb5f2abc382662e8efe4deddabf9a262d0ea638d14a13609a7f ;;
    *) exit 2 ;;
esac
chmod +x disc original
sha256sum disc original
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true
timeout 240 ./original "$1" 0 frames --fivefold --snapshots
cmp frames/snapshots/0000.bin frames/restart.bin
timeout 300 ./disc magnetic-start "$1" frames/restart.bin field.seed > input.log
printf '%s  field.seed\n' "$field" | sha256sum -c -
status=0
timeout 600 ./disc magnetic-resolution "$1" frames/restart.bin field.seed || status=$?
cmp frames/snapshots/0000.bin frames/restart.bin
printf '%s  field.seed\n' "$field" | sha256sum -c -
exit "$status"
