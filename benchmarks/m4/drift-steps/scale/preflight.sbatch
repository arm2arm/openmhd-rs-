#!/bin/bash
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LC_ALL=C
sha256sum --strict --quiet -c inputs.sha256
mkdir lib
gzip -dc runtime.gz > lib/libm.so.6
gzip -dc driver.gz > driver
chmod 700 driver
srun --exact --ntasks=1 --cpus-per-task=32 --cpu-bind=cores --kill-on-bad-exit=1 python3 -B case.py
sha256sum --strict --quiet -c inputs.sha256
sha256sum direct.trace partial.trace resumed.trace result.json inputs.sha256 > verified.sha256
