#!/bin/bash
#SBATCH --output=scale-%j.log
set -euo pipefail
umask 077
# The campaign directory contains the sealed executable and a site-local
# runtime setup. It must not include private paths in the published traces.
here="$PWD"
cd ..
source "$here/ohpc.sh"
cd "$here"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for list in inputs.sha256 binary.sha256 scaling.sha256; do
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
python3 -B run.py "$@"
echo "COMPLETE $SLURM_JOB_ID"
