#!/bin/bash
set -euo pipefail

stage=$1
manifest=$2
shift 2
cd "$stage"
printf '%s  inputs.sha256\n' "$manifest" | sha256sum --strict -c -
sha256sum --strict -c inputs.sha256 --quiet
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$stage/source/scripts:$stage/source/alfven:$stage/source/events"
if [[ $1 == pair ]]; then
    for parent in "${@:2}"; do
        (cd "$stage/runs/$parent"; sha256sum --strict -c sha256.txt --quiet)
    done
fi
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    /usr/bin/python3 -BS run_resolved_limiters_slurm.py "$stage" "$@"
sha256sum --strict -c inputs.sha256 --quiet
cd "$stage/runs/$SLURM_JOB_ID"
if [[ $1 == pair ]]; then
    sha256sum summary.json pair-1.json pair-2.json >sha256.txt
else
    sha256sum native.json review.json stdout.raw stderr catalog.txt >sha256.txt
fi
sha256sum --strict -c sha256.txt --quiet
