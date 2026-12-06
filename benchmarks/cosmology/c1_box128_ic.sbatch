#!/bin/bash
set -euo pipefail
cd "$1"
sha256sum --strict -c ic-inputs.sha256
root=$PWD
read -r revision tree < gadget-revision.txt
mkdir gadget
git -C gadget init -q
cp pack-*.idx pack-*.pack gadget/.git/objects/pack/
printf '%s\n' "$revision" > gadget/.git/shallow
git -C gadget checkout -q --detach "$revision"
test "$(git -C gadget rev-parse HEAD^{tree})" = "$tree"
git -C gadget diff --exit-code HEAD

export MODULEPATH=${MODULEPATH:-/opt/ohpc/pub/modulefiles}
source /opt/ohpc/admin/lmod/lmod/init/bash
module load gnu15/15.2.0 openmpi5/5.0.10 fftw/3.3.11 gsl/2.8 hdf5/2.1.1
module -t list
mpicxx --showme:version
g++ --version
cd gadget
SYSTYPE=Generic-gcc make -j "$SLURM_NTASKS" \
    CONFIG="$root/Gadget4Config.sh" PYTHON=python3 \
    'OPTIMIZE=-O2 -Wall -march=x86-64' \
    "GSL_INCL=-I$GSL_INC" "GSL_LIBS=-L$GSL_LIB -lgsl -lgslcblas" \
    "FFTW_INCL=-I$FFTW_INC" "FFTW_LIBS=-L$FFTW_LIB -lfftw3" \
    "HDF5_INCL=-I$HDF5_INC" "HDF5_LIBS=-L$HDF5_LIB -lhdf5 -lz"
grep -F "$revision" build/version.cc
ldd Gadget4
cd "$root"
mkdir reference
mpiexec --bind-to core --mca pml ob1 --mca btl self,sm \
    -n "$SLURM_NTASKS" ./gadget/Gadget4 gadget_c1_box128.txt 6
test "$(find reference -maxdepth 1 -name '*.hdf5' -type f -print)" = \
    "reference/snapshot_ics_000.hdf5"
sha256sum gadget/Gadget4 reference/snapshot_ics_000.hdf5 > ic-outputs.sha256.partial
mv ic-outputs.sha256.partial ic-outputs.sha256
