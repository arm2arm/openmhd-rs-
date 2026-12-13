#!/bin/bash
#SBATCH --job-name=omh-sheet
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:30:00
#SBATCH --mem=94G
#SBATCH --output=sheet-check-%j.log
set -eu
source ohpc.sh
sha256sum --check sheet.sha256
sha256sum --check sheet-input.sha256
python3 -B check-sheet.py "$@"
