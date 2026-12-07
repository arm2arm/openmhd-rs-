#!/bin/bash
set -euo pipefail

stage=$1
previous=$2
stage_sha=$3
phase=$4
selection=${5:-}
cd "$stage"
printf '%s  stage.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --strict -c stage.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$stage/template/input"
case "$phase" in
    gate)
        exec python3 -B stage_slurm_travelling_fourth.py "$stage" "$previous"
        ;;
    window)
        case "$selection" in 8|9|10) ;; *) exit 16 ;; esac
        destination="$stage/windows/$selection"
        python3 -B compare_c02_travelling_fourth.py "$stage" native "$selection"
        mkdir "$destination/submission"
        printf '%s\n' "$SLURM_JOB_ID" > "$destination/submission/job-id.txt"
        exec bash "$destination/slurm_checkpoint_window.sbatch" "$destination"
        ;;
    pair)
        exec srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
            python3 -B compare_c02_travelling_fourth.py "$stage" pair "$selection"
        ;;
    *) exit 16 ;;
esac
