#!/bin/bash
set -euo pipefail
root=$1
native_id=$2
case "$native_id" in ''|*[!0-9]*) exit 2 ;; esac
cd "$root"
sha256sum --strict -c inputs.sha256 > /dev/null
native="$root/runs/$native_id"
(
    cd "$native"
    test "$(cat job.id)" = "$native_id"
    test "$(cat native-returncode.txt)" = 0
    sha256sum --strict -c outputs.sha256
)
out="$root/reviews/$SLURM_JOB_ID"
mkdir "$out"
printf '%s\n' "$SLURM_JOB_ID" > "$out/review-job.id"
printf '%s\n' "$native_id" > "$out/native-job.id"
export PYTHONPATH="$root/inputs/benchmarks/m2/alfven:$root/inputs/scripts"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 LC_ALL=C
srun --ntasks=1 --cpus-per-task=4 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B inputs/review_period.py inputs "$native/native.stdout" "$native/timing.json" "$out/review.json"
(
    cd "$native"
    sha256sum --strict -c outputs.sha256
)
sha256sum --strict -c inputs.sha256 > /dev/null
cd "$out"
sha256sum review-job.id native-job.id review.json native.gz > review.sha256
sha256sum --strict -c review.sha256
