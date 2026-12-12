#!/bin/bash
#SBATCH --job-name=omh-mpi96-checks
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:28:00
#SBATCH --mem=94G
#SBATCH --output=matrix-%j.log
set -eu
source ohpc.sh
sha256sum --check binary.sha256
python3 -B matrix.py "$@"
