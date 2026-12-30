#!/bin/bash -l
#SBATCH -p normal,huge -N 1 --exclusive -t 04:00:00 -o log/%x-%j.log
# arepo.sh SIDE : AREPO with a magnetic seed field, from the same first state as the gas box
cd "$SLURM_SUBMIT_DIR"; hostname; date -u
module load gsl/2.7 fftw/3.3.8 hdf5/1.10.8 2>&1
C=$PWD/../arepo-check; name=arepo-magnetic-$1; mkdir -p $name/output; cd $name
if [ ! -x Arepo ]; then
  rm -rf code; cp -r $C/src code; cp $C/Config.sh code/Config.sh; cp $C/param.txt $C/epochs.txt .
  if [ $1 = 32 ]; then sed -i 's/^PMGRID=.*/PMGRID=64/' code/Config.sh; sed -i 's/0\.03125/0.0625/' param.txt; fi
  printf 'MHD\nMHD_POWELL\nMHD_POWELL_LIMIT_TIMESTEP\nMHD_SEEDFIELD\nRIEMANN_HLLD\n' >> code/Config.sh
  printf 'MHDSeedDir 4\nMHDSeedValue 1e-14\n' >> param.txt
  echo "SYSTYPE=\"Local\"" > code/Makefile.systype; ln -sf $C/ics-$1.hdf5 ics.hdf5
  (cd code; make -j 48 PYTHON=true CC=mpicc OPTIMIZE="-std=c11 -O3 -g" MPICH_LIB=-lmpi GSL_INCL="-I$GSL_INC" GSL_LIB="-L$GSL_LIB -lgsl -lgslcblas" FFTW_INCL="-I$FFTW_INC" FFTW_LIBS="-L$FFTW_LIB" HDF5_INCL="-I$HDF5_INC -DH5_USE_16_API" HDF5_LIB="-L$HDF5_LIB -lhdf5 -lz" > ../build.log 2>&1); cp code/Arepo . || { tail -n 20 build.log; exit 1; }
fi
sha256sum Arepo; cat code/Config.sh
[ "$2" = build ] && exit 0
flag=; [ -s output/restartfiles/restart.0 ] && flag=1
time mpirun -np 48 ./Arepo param.txt $flag >> run.log 2>&1
tail -n 5 run.log; ls output | tail -n 20; date -u
