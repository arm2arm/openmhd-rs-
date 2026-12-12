#!/bin/bash
# Compare a frozen 32-step REANA sample with two Newton thread layouts.
# Submit once per fixture and motion using 48 physical CPUs, 32 GiB.
set -euo pipefail
umask 077
cd "$1"
sha256sum --strict --quiet -c inputs.sha256
driver=$PWD/driver
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
py=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
for count in 32 48; do
    mkdir "team-$count"
    (
        cd "team-$count"
        export RAYON_NUM_THREADS="$count"
        srun --exact --ntasks=1 --cpus-per-task="$count" --cpu-bind=cores --kill-on-bad-exit=1 \
            "$py" ../prefix.py "$driver" "$count"
    )
done
