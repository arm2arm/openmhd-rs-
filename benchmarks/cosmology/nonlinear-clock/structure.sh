#!/bin/bash
#SBATCH --job-name=omh-structure
#SBATCH --nodes=1
#SBATCH --ntasks=6
#SBATCH --cpus-per-task=8
#SBATCH --time=00:25:00
#SBATCH --mem=100G
#SBATCH --output=structure-%j.log
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
sha256sum --check structure.sha256
python=$2/environment/bin/python
"$python" -B -c 'import numpy,scipy,h5py;print(numpy.__version__,scipy.__version__,h5py.__version__)'
srun --exact --cpu-bind=cores --kill-on-bad-exit=1 "$python" -B structure.py "$1" measure
"$python" -B structure.py "$1" review
sha256sum --check structure.sha256
