#!/bin/bash
# Paired Newton diagnostic for a complete, independently staged REANA release.
# Use 32 cores, 32 GiB. Keep every accepted 512-step checkpoint in this directory.
set -euo pipefail
umask 077
cd "$1"
sha256sum --strict --quiet -c inputs.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
test "$RAYON_NUM_THREADS" -eq 32
printf '%s %s %s\n' "$SLURM_JOB_ID" "$SLURMD_NODENAME" "$RAYON_NUM_THREADS" > placement.txt
py=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
worker() {
    srun --exact --ntasks=1 --cpus-per-task=32 --cpu-bind=cores --kill-on-bad-exit=1 "$py" -B "$@"
}
mkdir team-32
(
    cd team-32
    gzip -dc ../driver.gz > driver
    chmod 700 driver
    worker ../prefix.py "$PWD/driver" 32
)
test -s team-32/result.json
export PYTHONPATH=$PWD/readers.zip
worker case.py
sha256sum --strict --quiet -c inputs.sha256
sha256sum inputs.sha256 placement.txt team-32/result.json run.json initial.gz trace.gz > outputs.sha256
