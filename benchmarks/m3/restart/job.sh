#!/bin/bash
set -euo pipefail
umask 077
source ./environment.sh
sha256sum --strict -c --quiet binary.sha256
sha256sum --strict -c --quiet case.sha256
sha256sum --strict -c --quiet launch.sha256
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir "$1"
cd "$1"
if test "$3" = serial; then
    srun --cpu-bind=cores -n 1 -c 1 python3 -B ../allocation.py "$@"
else
    python3 -B ../allocation.py "$@"
fi
echo "COMPLETE $SLURM_JOB_ID"
