export MPIPREFIX=/opt/ohpc/pub/mpi/openmpi5-gnu15/5.0.10
if [ ! -x "$MPIPREFIX/bin/mpicc" ]; then
 MPIPREFIX=$(dirname "$(dirname "$(find -L /opt/ohpc/pub/mpi/openmpi5-gnu15 -name mpicc -print -quit)")")
fi
export PATH="$MPIPREFIX/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$MPIPREFIX/lib:$MPIPREFIX/lib64:${LD_LIBRARY_PATH:-}"
for d in /opt/ohpc/pub/compiler/gcc/15* /opt/ohpc/pub/libs/pmix/* /opt/ohpc/pub/mpi/ucx-ohpc/* /opt/ohpc/pub/mpi/libfabric/*; do
 if [ -d "$d" ]; then
 export PATH="$d/bin:$PATH"
 export LD_LIBRARY_PATH="$d/lib64:$d/lib:$LD_LIBRARY_PATH"
 fi
done
export MPICC="$MPIPREFIX/bin/mpicc"
export LIBCLANG_PATH=/usr/lib64
export CARGO_HOME="$PWD/cargo"
export CARGO_TARGET_DIR="$PWD/target"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
