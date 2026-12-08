#!/bin/bash
# Reduce one C03 phase on Newton against the frozen gates and stop rules.
#
#   review.sbatch CAMPAIGN phase1
#   review.sbatch CAMPAIGN phase2 CT_ROOT
#
# Phase 2 reads the pinned Athena++ CT endpoint tables listed in
# ct_tables_newton.txt under CT_ROOT; the reviewers check their sha256 pins.
set -euo pipefail

campaign=$1
phase=$2
cd "$campaign"
sha256sum --quiet --strict -c binaries.sha256
src="$campaign/source"
py=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
export PYTHONPATH="$src/benchmarks/m2/c03:$src/benchmarks/m2/c03/athena:$src/benchmarks/m2/advection:$src/benchmarks/m2/alfven:$src/scripts:$src/reana"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
reducer="$src/benchmarks/m2/c03/review_c03_campaign.py"
if [ "$phase" = phase1 ]; then
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores "$py" -B "$reducer" phase1 "$campaign"
else
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores "$py" -B "$reducer" phase2 "$campaign" \
        "$3" "$src/benchmarks/m2/c03/slurm/ct_tables_newton.txt"
fi
