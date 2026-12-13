#!/bin/bash
#SBATCH --job-name=omh-pair
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=2
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=48
#SBATCH --time=02:00:00
#SBATCH --mem=60G
#SBATCH --output=pair-%j.log
set -eu
source ohpc.sh
sha256sum --check pair.sha256
export RAYON_NUM_THREADS=48
base=$PWD
mkdir "pair-$SLURM_JOB_ID"
cd "pair-$SLURM_JOB_ID"
cp "$base/pair-revision" "$base/pair.sha256" .
printf '%s\n' "$@" >args.txt
srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 --ntasks="$SLURM_NTASKS" --ntasks-per-node=1 --cpus-per-task=48 \
  python3 -B "$base/affinity.py" "$base/pair-sim" 48 "$@"
