#!/bin/bash
#SBATCH --job-name=omh-tree96
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:48:00
#SBATCH --mem=94G
#SBATCH --output=tree-force-%j.log
set -eu
source ohpc.sh
sha256sum --check tree.sha256
python3 -B tree-force.py "$@"
