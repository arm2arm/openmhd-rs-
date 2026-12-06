#!/bin/bash
set -euo pipefail

root=$1
history=$2
window=$3
cd "$root"
sha256sum --quiet --strict -c stage.sha256
export PYTHONPATH="$root:$history/source"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B controller.py "$root" "$history" advance "$window"
sha256sum --quiet --strict -c stage.sha256
