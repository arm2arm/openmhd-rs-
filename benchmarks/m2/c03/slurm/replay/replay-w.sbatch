#!/bin/bash
# Owner-approved diagnostic replay of the failed rigid-rest 64^3 vortex (job 1547),
# outside the frozen plan; the gate verdict stays failed. The registered source
# plus the output-only --watch patch, with the arguments, threads and binding of
# 1547. Restores require the writing executable, so this executable writes its
# own step-1060 checkpoint (watch off) and resumes from it with the watch on.
# Both traces must equal 1547's byte for byte; otherwise the job stops.
#   replay-w.sbatch CAMPAIGN COUNT IDS TAG [SEGMENT]
set -euo pipefail
C=$1
count=$2
ids=$3
tag=$4
segment=${5:-1}
R=$C/replay-vortex-n64-rigid
cd "$R"
sha256sum --quiet --strict -c binaries.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
# The executable writes its own stdout and stderr, as under run_c03_case.py.
run_to() {
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=0 \
        bash -c 'out=$1; err=$2; shift 2; exec "$@" > "$out" 2> "$err"' bash "$@"
}
driver=$R/bin/m2c-c03-watch
orig=$C/runs/vortex-n64-rigid/seg-000.out
if [ "$segment" = 1 ]; then
    start=$(date +%s.%N)
    code=0
    run_to w-seg.out w-seg.err "$driver" --projected-initial-v1 segment periodic-orszag-tang-v1 64 8 \
        rigid-rest 1.0 6144 1060 "$R/w-1060.ckpt" || code=$?
    printf 'w-seg %s %s %s %s\n' "$SLURM_JOB_ID" "$code" "$start" "$(date +%s.%N)" >> jobs.log
    size=$(stat -c %s w-seg.out)
    if [ "$code" = 0 ] && cmp w-seg.out <(head -c "$size" "$orig") > w-seg.cmp 2>&1; then
        echo "w-seg identical-prefix $size $(grep -c '^STAGE ' w-seg.out)" >> compare.txt
    else
        echo "w-seg DIFFERS $code $(tr '\n' ' ' < w-seg.cmp)" >> compare.txt
        exit 0
    fi
    tail -c +"$((size + 1))" "$orig" > expected-tail.out
fi
grep -q '^w-seg identical-prefix ' compare.txt
start=$(date +%s.%N)
code=0
run_to "w$tag.out" "w$tag.err" "$driver" --projected-initial-v1 --watch "$count" 1060 "$ids" \
    resume periodic-orszag-tang-v1 64 8 rigid-rest 1.0 6144 40 "$R/w-1060.ckpt" "$R/w$tag-never.ckpt" || code=$?
printf 'w%s %s %s %s %s %s %s\n' "$tag" "$SLURM_JOB_ID" "$code" "$count" "$ids" "$start" "$(date +%s.%N)" >> jobs.log
grep -v '^WATCH' "w$tag.out" > "w$tag.stripped"
if cmp "w$tag.stripped" expected-tail.out > "w$tag.cmp" 2>&1 \
    && cmp "w$tag.err" "$C/runs/vortex-n64-rigid/seg-000.err" >> "w$tag.cmp" 2>&1; then
    echo "w$tag identical-tail $code $(grep -c '^STAGE ' "w$tag.stripped") stages $(grep -c '^WATCH_CELL ' "w$tag.out") watched cell lines" >> compare.txt
else
    echo "w$tag DIFFERS $code $(tr '\n' ' ' < "w$tag.cmp")" >> compare.txt
fi
sha256sum w-seg.out w-1060.ckpt "w$tag.out" "w$tag.err" expected-tail.out "$orig" >> compare.txt
