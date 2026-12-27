#!/bin/bash
set -euo pipefail
export RAYON_NUM_THREADS=16 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x disc original
case "$1" in kinetic) wrong=thermal ;; thermal) wrong=kinetic ;; *) exit 2 ;; esac
echo "driver_sha256 $(sha256sum disc | cut -d' ' -f1)"
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true
timeout 240 ./original "$1" 0 frames --fivefold --snapshots
cmp frames/snapshots/0000.bin frames/restart.bin
if ./disc magnetic-start "$wrong" frames/restart.bin reject.seed >wrong.log 2>&1; then exit 13; fi
grep -q 'registered fivefold frame zero' wrong.log
head -c 1024 frames/restart.bin > damaged.bin
if ./disc magnetic-start "$1" damaged.bin reject.seed >bad.log 2>&1; then exit 14; fi
grep -q 'registered fivefold frame zero' bad.log
test ! -e reject.seed
timeout 300 ./disc magnetic-start "$1" frames/restart.bin field.seed
cmp frames/snapshots/0000.bin frames/restart.bin
sha256sum field.seed
echo COMPLETE
