#!/bin/bash
#SBATCH --job-name=omh-kicks
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:10:00
#SBATCH --mem=90G
#SBATCH --output=kicks-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check kicks.sha256
out=kicks-$SLURM_JOB_ID
mkdir "$out"
cp "$1/sheet-force" "$out/"
cp "$1/revision" "$out/"
cmp "$1/sheet-force" "$out/sheet-force"
cat "$out/revision"
sha256sum "$out/sheet-force"
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1
srun --exact --mpi=none --cpu-bind=cores --kill-on-bad-exit=1 --ntasks=96 --ntasks-per-node=48 --cpus-per-task=1 python3 -B kicks.py
echo COMPLETE "$SLURM_JOB_ID"
