#!/bin/bash
# Submit from the preflight directory. Keep every input and checkpoint.
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LC_ALL=C
test "$SLURM_CPUS_PER_TASK" -eq 32
sha256sum --strict --quiet -c continue.sha256
sha256sum --strict --quiet -c inputs.sha256
sha256sum --strict --quiet -c verified.sha256
srun --exact --ntasks=1 --cpus-per-task=32 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B continue_local.py
sha256sum --strict --quiet -c continue.sha256
sha256sum --strict --quiet -c inputs.sha256
sha256sum --strict --quiet -c verified.sha256
sha256sum progress.json continue.sha256 verified.sha256 > terminal.sha256
