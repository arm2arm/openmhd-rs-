#!/usr/bin/env bash
set -euo pipefail

controller=$1
manifest=$2
shift 2
cd "$controller"
printf '%s  controller.sha256\n' "$manifest" | sha256sum --strict -c -
sha256sum --quiet --strict -c controller.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B handoff_b01_slurm.py "$controller" "$@"
sha256sum --quiet --strict -c controller.sha256
