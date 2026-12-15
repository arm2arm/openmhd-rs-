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
for list in inputs.sha256 binary.sha256 scale.sha256; do
    sha256sum --strict --quiet --check "$list"
done
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
"${PYTHON:-python3.12}" -B incident_scale.py "$@"
echo "COMPLETE $SLURM_JOB_ID"
