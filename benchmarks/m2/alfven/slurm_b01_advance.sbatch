#!/bin/bash
set -euo pipefail

controller=$1
wave=$2
previous=$3
destination=$4
shift 4
cd "$controller"
sha256sum --strict -c controller.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B advance_b01_slurm.py "$previous" "$wave" "$destination" "$@"
sha256sum --strict -c controller.sha256
