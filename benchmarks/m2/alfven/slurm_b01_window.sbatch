#!/bin/bash
set -euo pipefail
root=$1
cd "$root"
case "$SLURM_CPUS_PER_TASK" in 4|8|12) ;; *) exit 2 ;; esac
sha256sum --strict -c inputs.sha256
out="$root/runs/$SLURM_JOB_ID"
mkdir "$out"
printf '%s\n' "$SLURM_JOB_ID" > "$out/job.id"
cp -p inputs/* "$out/"
cd "$out"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B slurm_b01_window.py > native-review.log 2>&1
(cd "$root" && sha256sum --strict -c inputs.sha256)
sha256sum job.id result.json checkpoint.json checkpoint.bin review.json verified.json \
    stdout.raw stdout.gz stderr.txt native-review.log > outputs.sha256
sha256sum --strict -c outputs.sha256
