#!/bin/bash
# Keep the raw per-rank MOVE records separate from output and advancing.
set -euo pipefail
umask 077
here="$PWD"
cd ..
source "$here/ohpc.sh"
cd "$here"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
unset PYTHONOPTIMIZE PYTHONPATH
sha256sum --strict --quiet -c inputs.sha256 binary.sha256 mean.sha256 probe.sha256
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
n="$SLURM_NTASKS"
t="$SLURM_CPUS_PER_TASK"
opts=(--peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd --local-sweeps
      --incident-supports --owner-columns --owner-lloyd --split-mean --split-gas
      --owner-rollback --reject-window)
case "$n.$t" in
  1.1) policy=forced; opts=(); threads=serial ;;
  3.2|8.1) policy=assembly; threads="$t"
    test "$SLURM_NNODES" = 2
    grep -Fqx "COMPLETE $1" "probe-$1.log" ;;
  *) exit 2 ;;
esac
out="probe-$SLURM_JOB_ID"
mkdir "$out"
cd "$out"
for name in before driver; do
    srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
         --nodes="$SLURM_NNODES" --ntasks="$n" --cpus-per-task="$t" \
         --output="$name-%t.txt" --error="$name-%t.log" \
         python3.12 -B "$here/affinity.py" "$here/$name" "$threads" "${opts[@]}" \
         irregular mixed new end "$name" "$policy"
    if test "$n" != 1; then cmp "$name" "$here/probe-$1/$name"; fi
    for ((r=0;r<n;r++));do
        test "$(grep -c "^TICK $r " "$name-$r.txt")" = 16
        if test "$n" != 1;then
          test "$(grep -c "^MOVE $r " "$name-$r.log")" = 4
          test "$(grep -c "^RESTORED $r " "$name-$r.log")" = 1
        fi
    done
done
sha256sum before driver *.log *.txt > outputs.sha256
sha256sum outputs.sha256
echo COMPLETE "$SLURM_JOB_ID"
