#!/bin/bash
set -euo pipefail

controller=$1
source_stage=$2
destination=$3
task=$4
array=$5
original_digest=$6
name=$7
controller_digest=$8

cd "$controller"
printf '%s  controller.sha256\n' "$controller_digest" | sha256sum --strict -c -
sha256sum --strict --quiet -c controller.sha256
test "$SLURM_CPUS_PER_TASK" -eq 1
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$source_stage/source"
python3 -BS "$controller/advance_slurm_residual_segment.py" "$source_stage" "$destination" \
    "$task" "$array" "$original_digest" "$name"
sha256sum --strict --quiet -c controller.sha256
