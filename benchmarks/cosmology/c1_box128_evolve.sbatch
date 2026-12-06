#!/bin/bash
set -euo pipefail
cd "$1"
sha256sum --strict -c ic-inputs.sha256
sha256sum --strict -c ic-outputs.sha256
sha256sum --strict -c evolution-inputs.sha256
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONNOUSERSITE=1
packages=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/c1-box128-python.XXXXXXXX")
trap 'rm -rf -- "$packages"' EXIT
for wheel in wheels/*.whl; do
    python3 -m zipfile -e "$wheel" "$packages"
done
export PYTHONPATH=$packages
python3 -B -c 'import h5py, numpy; print("h5py", h5py.__version__, "NumPy", numpy.__version__)'
python3 -B run_box128_log16.py "$PWD"
