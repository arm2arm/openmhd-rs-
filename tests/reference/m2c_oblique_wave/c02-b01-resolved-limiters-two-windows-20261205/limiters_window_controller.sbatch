#!/bin/bash
set -euo pipefail
stage=$1
manifest=$2
phase=$3
cd "$stage"
printf '%s  controller.sha256\n' "$manifest" | sha256sum --strict -c -
sha256sum --strict -c controller.sha256 --quiet
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$stage/source"
/usr/bin/python3 -BS release_limiters_windows.py "$stage" "$phase"
sha256sum --strict -c controller.sha256 --quiet
