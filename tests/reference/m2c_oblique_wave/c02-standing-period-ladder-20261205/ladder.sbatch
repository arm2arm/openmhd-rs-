#!/usr/bin/env bash
set -euo pipefail

stage=$1
stage_hash=$2
finest=$3
native_id=$4
review_id=$5

cd "$stage"
printf '%s  stage.sha256\n' "$stage_hash" | sha256sum --strict -c -
sha256sum --strict -c stage.sha256
(
    cd "$finest"
    sha256sum --strict -c "$stage/finest-inputs.sha256"
    sha256sum --strict -c inputs.sha256
)
review="$finest/reviews/$review_id"
(
    cd "$review"
    test "$(cat native-job.id)" = "$native_id"
    test "$(cat review-job.id)" = "$review_id"
    sha256sum --strict -c review.sha256
)

work="$stage/reductions/$SLURM_JOB_ID"
mkdir -p "$stage/reductions"
mkdir "$work"
export PYTHONPATH="$finest/inputs/scripts"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
reader="$finest/inputs/benchmarks/m2/alfven/review_evolution.py"
python3 -B "$reader" newton-period "$finest/inputs/case.json" "$review/review.json" \
    "$finest/inputs.sha256" "$review/origin.json" "$work/finest-period.json"
cmp "$work/finest-period.json" "$review/period.json"
status=0
python3 -B "$reader" ladder "$stage/n8/period.json" "$stage/n16/period.json" \
    "$stage/n32/period.json" "$work/finest-period.json" "$work/ladder.json" || status=$?
printf '%s\n' "$status" > "$work/ladder-returncode.txt"
if [ -f "$work/ladder.json" ]; then
    (
        cd "$work"
        sha256sum finest-period.json ladder.json ladder-returncode.txt > reduction.sha256
        sha256sum --strict -c reduction.sha256
    )
fi
sha256sum --strict -c stage.sha256
exit "$status"
