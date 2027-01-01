#!/bin/bash
# Submit from a fresh directory containing kh2027, run.sh and any mask.
set -euo pipefail
export RAYON_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}"
mkdir "$1"
cd "$1"
shift
srun --cpu-bind=cores --ntasks=1 --cpus-per-task="$RAYON_NUM_THREADS" ../kh2027 "$@" > history.csv
