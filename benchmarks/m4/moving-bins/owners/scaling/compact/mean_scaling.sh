#!/bin/bash
#SBATCH --output=mean-%j.log
set -euo pipefail
umask 077
here="$PWD"
cd ..
source "$here/ohpc.sh"
cd "$here"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
unset PYTHONOPTIMIZE PYTHONPATH
for list in inputs.sha256 binary.sha256 mean.sha256; do
    sha256sum --strict --quiet --check "$list"
done
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
"${PYTHON:-python3.12}" -B mean_scaling.py 16 "$@"
echo "COMPLETE $SLURM_JOB_ID"
