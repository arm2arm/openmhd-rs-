#!/bin/bash
# Run one authorized 64³ C03 endpoint from the calibrated release binary.
set -euo pipefail

run=$1
driver=$2
expected_sha=$3
motion=$4
case "$motion" in
    fixed|rigid-rest) ;;
    *) exit 2 ;;
esac
cd "$run"
test "$(id -un)" = arm2arm
threads=$SLURM_CPUS_PER_TASK
test "$(sha256sum "$driver" | cut -d ' ' -f 1)" = "$expected_sha"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads" OPENMHD_M4_TIMING=1
trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.txt' EXIT
argv=(--projected-initial-v1 --dual-energy-v1 --mhd-local-steps-v1
      evolve periodic-orszag-tang-v1 64 "$threads" "$motion" 1.0 384)
printf '%s\n' "${argv[@]}" > argv.txt
printf '%s\n' "$expected_sha" > binary.sha256
printf '%s %s\n' "$SLURM_JOB_ID" "$(date -u +%FT%TZ)" > started.txt
srun --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
    "$driver" "${argv[@]}" > trace.txt 2> evolution.stderr
sha256sum trace.txt evolution.stderr > outputs.sha256
