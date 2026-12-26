#!/bin/bash
set -euo pipefail
export RAYON_NUM_THREADS=16 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RUST_TEST_THREADS=1
case "$1" in kinetic|thermal) ;; *) exit 2 ;; esac
chmod +x disc
sha256sum disc
date -u
cat /sys/fs/cgroup/cpu.max 2>/dev/null || true
mkdir -p snapshots
for i in $(seq 0 100); do
  num=$(printf '%04d' "$i")
  timeout 240 ./disc "$1" "$i" frames
  sed -n "$((i+1))p" "$1.manifest" | sha256sum --check -
  sha=$(sha256sum frames/restart.bin | cut -d' ' -f1)
  cp frames/restart.bin "snapshots/$num.bin"
  printf '%s  snapshots/%s.bin\n' "$sha" "$num" >> checksums
  echo "READY $num $sha"
done
cat frames/columns.tsv frames/row-*.tsv > history.tsv
sha256sum --check --quiet "$1.manifest"
sha256sum --check --quiet checksums
date -u
echo 'ALL FRAME, HISTORY AND FINAL CHECKPOINT HASHES MATCH'
