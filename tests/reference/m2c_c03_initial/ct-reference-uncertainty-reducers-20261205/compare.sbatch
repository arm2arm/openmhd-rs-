#!/usr/bin/env bash
set -euo pipefail

stage=$1
profile=$2
archive=$3
candidate=$4
manifest=$5
cd "$stage"
printf '%s  stage.sha256\n' "$manifest" | sha256sum --strict -c -
sha256sum --quiet --strict -c stage.sha256
(cd "$candidate"; sha256sum --quiet --strict -c inputs.sha256)
(cd "$candidate/output"; sha256sum --quiet --strict -c sha256.txt)

work="$stage/results/$SLURM_JOB_ID"
mkdir -p "$stage/results"
mkdir "$work"
export PYTHONPATH="$candidate/input"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
status=0
srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B review_ct_extension.py "$profile/plan.json" "$archive" "$candidate" "$work/uncertainty.json" || status=$?
printf '%s\n' "$status" > "$work/returncode.txt"
if [ -f "$work/uncertainty.json" ]; then
    (cd "$work"; sha256sum uncertainty.json returncode.txt > sha256.txt; sha256sum --strict -c sha256.txt)
fi
sha256sum --quiet --strict -c stage.sha256
exit "$status"
