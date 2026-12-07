#!/bin/bash
set -euo pipefail
cd "$1"
selection=$2
root=$PWD
sha256sum --strict -c stage.sha256 inputs.sha256

export MODULEPATH=${MODULEPATH:-/opt/ohpc/pub/modulefiles}
source /opt/ohpc/admin/lmod/lmod/init/bash
module load gnu15/15.2.0 openmpi5/5.0.10 fftw/3.3.11 gsl/2.8 hdf5/2.1.1
module -t list
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1

if test "$selection" = canary; then
    read -r revision tree < gadget-revision.txt
    python3 -B - "$revision" "$tree" > reference-build.cfg <<'PY'
import json
import sys

with open("plan.json") as source:
    plan = json.load(source)
if sys.argv[1:] != [plan["gadget_commit"], plan["gadget_tree"]]:
    raise SystemExit("GADGET source does not match the registered revision and tree")
print(*plan["compile_options"], sep="\n")
PY
    mkdir gadget
    git -C gadget init -q
    cp pack-*.idx pack-*.pack gadget/.git/objects/pack/
    printf '%s\n' "$revision" > gadget/.git/shallow
    git -C gadget checkout -q --detach "$revision"
    test "$(git -C gadget rev-parse HEAD^{tree})" = "$tree"
    git -C gadget diff --exit-code HEAD
    (
        cd gadget
        SYSTYPE=Generic-gcc make -j "$SLURM_NTASKS" \
            CONFIG="$root/reference-build.cfg" PYTHON=python3 \
            'OPTIMIZE=-O2 -Wall -march=x86-64' \
            "GSL_INCL=-I$GSL_INC" "GSL_LIBS=-L$GSL_LIB -lgsl -lgslcblas" \
            "FFTW_INCL=-I$FFTW_INC" "FFTW_LIBS=-L$FFTW_LIB -lfftw3" \
            "HDF5_INCL=-I$HDF5_INC" "HDF5_LIBS=-L$HDF5_LIB -lhdf5 -lz"
        grep -F "$revision" build/version.cc
        ldd Gadget4
    )
fi

packages=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/c1-box128-reference.XXXXXXXX")
trap 'rm -rf -- "$packages"' EXIT
for wheel in wheels/*.whl; do
    python3 -m zipfile -e "$wheel" "$packages"
done
PYTHONPATH="$packages" python3 -B run_gadget_reference.py "$selection"
