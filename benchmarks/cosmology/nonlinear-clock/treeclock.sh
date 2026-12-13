#!/bin/bash
#SBATCH --job-name=omh-treeclock
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=40
#SBATCH --time=00:55:00
#SBATCH --mem=118G
#SBATCH --output=treeclock-%j.log
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
sha256sum --check clock-input.sha256
sha256sum --check treeclock.sha256
export PATH="$1/environment/bin:/usr/bin:/bin"
python -B treeclock.py all
