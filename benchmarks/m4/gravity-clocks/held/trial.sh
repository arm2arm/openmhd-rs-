#!/bin/bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=10G
#SBATCH --time=00:28:00
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}"
case "$1" in
  prefix|prefix-fine|prefix-held|contact|contact-fine|contact-held|adaptive|adaptive-fine|adaptive-held|boost|boost-fine|boost-held) ;;
  *) exit 2 ;;
esac
case "$2" in 1|2|4) ;; *) exit 2 ;; esac
test "$RAYON_NUM_THREADS" = 4
sha256sum --check --quiet gravity.sha256
sha256sum --check --quiet trial.sha256
trace="$1-$2-$SLURM_JOB_ID.txt"
test ! -e "$trace"
printf 'BEGIN %s %s %s %s\n' "$SLURM_JOB_ID" "$1" "$2" "$RAYON_NUM_THREADS"
cat revision gravity.sha256
test "$SLURM_JOB_NUM_NODES" = 1
test "$SLURM_JOB_NODELIST" = "${CASE_NODE:?}"
printf 'LAYOUT %s %s\n' "${CASE_SLOT:?}" "$RAYON_NUM_THREADS"
srun --cpu-bind=cores -n 1 -c 4 ./gravity blocks "$1" "$2" "$RAYON_NUM_THREADS" > "$trace"
test "$(grep -c '^MATCH ' "$trace")" = 1
sha256sum "$trace"
echo "COMPLETE $SLURM_JOB_ID"
