#!/bin/bash
set -euo pipefail
cd "$1"
shift
sha256sum --strict -c stage.sha256 inputs.sha256
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1
packages=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/c1-box128-block.XXXXXXXX")
trap 'rm -rf -- "$packages"' EXIT
for wheel in wheels/*.whl; do
    python3 -m zipfile -e "$wheel" "$packages"
done
PYTHONPATH="$packages" python3 -B run_block_probe.py "$@"
