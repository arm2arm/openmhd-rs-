#!/bin/bash
set -euo pipefail

stage=$1
campaign=$2
stage_sha=$3
phase=$4
cd "$stage"
printf '%s  stage.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --quiet --strict -c stage.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset PYTHONPATH
launch=(python3 -B c02_standing_fifth_ladder.py "$stage" "$campaign" "$phase")
case "$phase" in
    gate|prior-9-10|pair-8-9|pair-9-10)
        exec srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 "${launch[@]}"
        ;;
    window-8|window-9|window-10)
        "${launch[@]}"
        window="$stage/windows/${phase#window-}"
        exec bash "$window/slurm_checkpoint_window.sbatch" "$window"
        ;;
    *) exit 16 ;;
esac
