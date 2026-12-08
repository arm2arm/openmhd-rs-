#!/bin/bash
# One native segment of one frozen C03 matrix row, then its physical review.
# An unfinished chain that passes its review submits its own next segment;
# a failed segment or review stops the chain (the frozen stop rule).
#
#   run.sbatch CAMPAIGN ID STEPS TIME_LIMIT
set -euo pipefail

campaign=$1
id=$2
steps=$3
limit=$4
cd "$campaign"
sha256sum --quiet --strict -c binaries.sha256
src="$campaign/source"
py=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
runner="$src/benchmarks/m2/c03/run_c03_case.py"
export PYTHONPATH="$src/benchmarks/m2/c03:$src/benchmarks/m2/advection:$src/benchmarks/m2/alfven:$src/scripts:$src/reana"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
driver="$campaign/bin/m2c-c03-initial"
runs="$campaign/runs"
targets=()
case "$id" in
    advection-*)
        rest=${id#advection-}
        field=${rest%%-n*}
        n=${rest#*-n}
        n=${n%%-*}
        targets=(--targets "$campaign/targets/$field-$n/targets.txt")
        ;;
esac
bound() {
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 "$@"
}
test ! -e "$runs/$id/STOP"
if [ ! -e "$runs/$id/case.json" ]; then
    bound "$py" -B "$runner" prepare "$runs" "$id" "$driver" "${targets[@]}"
fi
start=$(date +%s.%N)
code=0
status=$(bound "$py" -B "$runner" segment "$runs" "$id" "$driver" "$steps" "${targets[@]}") || code=$?
printf '%s segment %s %s %s %s\n' "$SLURM_JOB_ID" "${status:-failed}" "$code" "$start" "$(date +%s.%N)" \
    >> "$runs/$id/jobs.log"
test "$code" = 0
"$py" -B "$runner" stitch "$runs" "$id" "${targets[@]}" > "$runs/$id/review-$SLURM_JOB_ID.json"
if [ "$status" = continue ]; then
    next=$(sbatch --parsable --job-name="$SLURM_JOB_NAME" --partition="$SLURM_JOB_PARTITION" --nodes=1 --ntasks=1 \
        --cpus-per-task="$SLURM_CPUS_PER_TASK" --mem="${SLURM_MEM_PER_NODE}M" --time="$limit" \
        --output="$campaign/logs/%x-%j.out" --error="$campaign/logs/%x-%j.err" \
        "$src/benchmarks/m2/c03/slurm/run.sbatch" "$campaign" "$id" "$steps" "$limit")
    printf '%s submitted %s\n' "$SLURM_JOB_ID" "$next" >> "$runs/$id/jobs.log"
fi
