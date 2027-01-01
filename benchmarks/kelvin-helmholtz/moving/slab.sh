#!/bin/bash
# Submit from a fresh directory with slab and the mask for digit runs.
set -euo pipefail
export RAYON_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}"
echo "CPUs per task $SLURM_CPUS_PER_TASK, Rayon $RAYON_NUM_THREADS" >&2
mkdir "$1"
cd "$1"
shift
srun --cpu-bind=cores --ntasks=1 --cpus-per-task="$RAYON_NUM_THREADS" ../slab "$@" > history.csv
