#!/bin/bash
set -euo pipefail
export RAYON_NUM_THREADS=16 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in kinetic|thermal) ;; *) exit 2 ;; esac
chmod +x disc
printf '%s\n' 'SOURCE fe362cd2fdb14c0795dd5f079c48c119c42482c8'
date -u
sha256sum disc
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true
# The frame at 5 Myr tests a checkpoint restart on this sample.
timeout 2400 ./disc "$1" 1 frames --fivefold --snapshots
cmp frames/snapshots/0001.bin frames/restart.bin
sha256sum frames/frame-0000.bin
echo 'FIRST COMPLETE'
timeout 41400 ./disc "$1" 100 frames --fivefold --snapshots
cmp frames/snapshots/0100.bin frames/restart.bin
test "$(find frames/snapshots -name '*.bin' | wc -l)" -eq 101
cat frames/columns.tsv frames/row-*.tsv > history.tsv
test "$(wc -l < history.tsv)" -eq 102
sha256sum frames/frame-*.bin history.tsv frames/restart.bin > hashes
sha256sum frames/snapshots/????.bin > snapshots.sha
test "$(wc -l < hashes)" -eq 103
echo 'FULL COMPLETE'
date -u
