#!/bin/bash
# Additional 32-cubed vortex diagnostic outside the registered C03 matrix.
set -euo pipefail
umask 077
cd "$1"
sha256sum --strict --quiet -c inputs.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
test "$RAYON_NUM_THREADS" -eq 32
printf '%s %s %s\n' "$SLURM_JOB_ID" "$SLURMD_NODENAME" "$RAYON_NUM_THREADS" > placement.txt
srun --exact --ntasks=1 --cpus-per-task=32 --cpu-bind=cores --kill-on-bad-exit=1 \
    /opt/ohpc/pub/apps/python-viz/3.12/bin/python3 -B case.py
sha256sum --strict --quiet -c inputs.sha256
sha256sum inputs.sha256 placement.txt run.json initial.gz trace.gz > outputs.sha256
