#!/bin/bash
#SBATCH --output=lloyd-%j.log
set -euo pipefail
umask 077
# The campaign directory contains the sealed executable and a site-local
# runtime setup. It must not include private paths in the published traces.
here="$PWD"
cd ..
source "$here/ohpc.sh"
cd "$here"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for list in inputs.sha256 binary.sha256 lloyd.sha256; do
    sha256sum --strict --quiet --check "$list"
done
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
# A neighbouring job can finish during this snapshot. Only emit a row
# when its allocation still exists. Always require our own allocation.
placement="placement-$SLURM_JOB_ID.txt"
while read -r job; do
    pins=$(scontrol show job -d "$job" 2>/dev/null | grep -E '^ *Nodes=[^ ]+ CPU_IDs=' || :)
    if test -n "$pins"; then
        printf 'job=%s\n%s\n' "$job" "$pins"
    fi
done < <(squeue --me -h -t R -o '%i') > "$placement"
grep -Fxq "job=$SLURM_JOB_ID" "$placement"
mode=compact-lloyd
probe=COMPACT
options=()
if [[ "$1" == "--local-lloyd" ]]; then
    mode=local-lloyd
    probe=LOCAL
    options=("$1")
    shift
elif [[ "$1" == "--owner-proofs" ]]; then
    mode=owner-proofs
    probe=PROOFS
    options=("$1")
    shift
fi
case "$1" in
direct)
    srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
        --nodes=2 -n 4 --ntasks-per-node=2 --cpus-per-task=1 \
        --output="fault-$SLURM_JOB_ID-%t.txt" ./faults "$1" "$mode"
    for rank in 0 1 2 3; do
        grep -Fxq "$probe $rank mismatch checksum generation path drift rollback retry" "fault-$SLURM_JOB_ID-$rank.txt"
    done
    ;;
*) "${PYTHON:-python3.12}" -B compact_run.py "${options[@]}" "$@" ;;
esac
echo "COMPLETE $SLURM_JOB_ID"
