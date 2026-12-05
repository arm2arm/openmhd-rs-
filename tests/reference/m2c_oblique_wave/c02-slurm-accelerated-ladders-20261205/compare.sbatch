#!/bin/bash
set -euo pipefail

stage=$1
campaign=$2
stage_sha=$3
shift 3
cd "$stage"
printf '%s  stage.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --quiet --strict -c stage.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset PYTHONPATH
exec srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B slurm_pair_from_checkpoint_schedule.py "$stage" "$campaign" "$@"
