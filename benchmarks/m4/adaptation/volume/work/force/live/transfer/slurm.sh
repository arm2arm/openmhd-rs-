#!/bin/bash
#SBATCH --output=run-%j.log
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
cd "$SLURM_SUBMIT_DIR"
sha256sum --strict --quiet -c records.sha256
here=$PWD
build=$(dirname "$here")
script=benchmarks/m4/adaptation/volume/work/force/live/transfer
cd "$build"
sha256sum --strict --quiet -c inputs.sha256 binary.sha256 controls.sha256
test "$(cat revision)" = "d72920bcbfbbd09d97052955f46cc667f98df615"
cd ..
source "$build/ohpc.sh"
cd "$here"
step=$1
case "$step" in
live|live-flow)
    method=$2
    level=$3
    name="$step-$method-$level"
    test "$SLURM_CPUS_PER_TASK" -eq 4
    test ! -e "$name.txt"
    srun --exact --kill-on-bad-exit=1 --cpu-bind=cores --ntasks=1 --cpus-per-task=4 \
        "$build/driver" "$step" "$method" "$level" 4 > "$name.txt"
    grep -Eq '^MATCH [a-f0-9]{64}$' "$name.txt"
    test "$(grep -c '^HISTORY ' "$name.txt")" -eq 3
    test "$(grep -c '^SAMPLE ' "$name.txt")" -eq "$((6*level))"
    if test "$step" = live-flow; then
        test "$(grep -c '^TRANSFERS ' "$name.txt")" -eq "$((3*level))"
    fi
    sha256sum "$name.txt" | tee "$name.sha256"
    ;;
audit)
    level=$2
    py=$3
    for method in cic direct tsc32 tsc64; do
        sha256sum --strict --quiet -c "live-$method-$level.sha256" "live-flow-$method-$level.sha256"
        "$py" -B "$script/transfer.py" "$method" "$level" \
            "live-flow-$method-$level.txt" "live-$method-$level.txt" > "$method-$level.json"
    done
    sha256sum *-"$level".json | tee "audit-$level.sha256"
    ;;
*) exit 1 ;;
esac
echo "COMPLETE $SLURM_JOB_ID"
