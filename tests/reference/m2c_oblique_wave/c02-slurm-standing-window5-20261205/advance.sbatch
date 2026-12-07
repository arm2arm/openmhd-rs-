#!/usr/bin/env bash
set -euo pipefail

control=$1
campaign=$2
comparisons=$3
finest=$4
destination=$5
stage_sha=$6
cd "$control"
printf '%s  stage.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --strict -c stage.sha256
export PYTHONPATH="$finest/input"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B advance_slurm_checkpoint_window.py "$campaign" "$comparisons" plan.json "$destination"
mkdir "$destination/submission"
printf '%s\n' "$SLURM_JOB_ID" > "$destination/submission/job-id.txt"
exec bash "$destination/slurm_checkpoint_window.sbatch" "$destination"
