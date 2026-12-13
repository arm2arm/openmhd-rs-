#!/bin/bash
#SBATCH --job-name=omh-subcycle
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=48
#SBATCH --time=00:40:00
#SBATCH --mem=118G
#SBATCH --output=cycle-%j.log
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
sha256sum --check clock-input.sha256
sha256sum --check subcycle.sha256
export PATH="$1/environment/bin:/usr/bin:/bin"
python -B subcycle.py all
