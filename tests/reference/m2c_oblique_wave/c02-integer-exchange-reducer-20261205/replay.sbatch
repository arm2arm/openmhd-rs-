#!/bin/bash
set -euo pipefail

stage=$1
original=$2
stage_sha=$3
cd "$stage"
printf '%s  inputs.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --strict -c inputs.sha256
cmp expected.json "$original/output/comparison.json"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

mkdir output
start=$(date +%s)
status=0
srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B -m compare_metric_event_windows "$original/input" output/comparison.json \
    >output/compare.stdout 2>output/compare.stderr || status=$?
printf '%s\n' "$status" > output/compare.returncode
printf '%s\n' "$(( $(date +%s) - start ))" > output/walltime.seconds
if (( status == 0 )); then
    cmp expected.json output/comparison.json || status=$?
fi
printf '%s\n' "$status" > output/returncode
printf '%s\n' "$SLURM_JOB_ID" > output/job-id.txt
(cd output; sha256sum -- * > sha256.txt)
exit "$status"
