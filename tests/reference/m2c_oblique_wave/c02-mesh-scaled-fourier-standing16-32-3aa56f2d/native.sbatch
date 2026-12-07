#!/bin/bash
set -euo pipefail
root=$1
cd "$root"
test "$SLURM_CPUS_PER_TASK" -eq 4
sha256sum --strict -c inputs.sha256 > /dev/null
out="$root/runs/$SLURM_JOB_ID"
mkdir "$out"
printf '%s\n' "$SLURM_JOB_ID" > "$out/job.id"
scratch=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/openmhd-standing32-${SLURM_JOB_ID}.XXXXXXXX")
printf '%s\n' "$scratch" > "$out/scratch-path.txt"
cp inputs/program inputs/catalog.txt inputs/run_timed.py "$scratch/"
for file in program catalog.txt run_timed.py; do
    cmp "inputs/$file" "$scratch/$file"
done
ldd "$scratch/program" > "$out/ldd.txt"
if grep -q 'not found' "$out/ldd.txt"; then exit 1; fi
cd "$scratch"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 LC_ALL=C
set +e
srun --ntasks=1 --cpus-per-task=4 --cpu-bind=cores --kill-on-bad-exit=1 \
    timeout --kill-after=30 28800 python3 -B run_timed.py ./program --time-stages \
    evolve-compact-cell-averages-mesh-scaled-residual-v1 standing catalog.txt 4 512 \
    > native.stdout 2> native.stderr
rc=$?
set -e
printf '%s\n' "$rc" > "$out/native-returncode.txt"
cp native.stdout native.stderr "$out/"
if test -f timing.json; then cp timing.json "$out/"; fi
cd "$root"
sha256sum --strict -c inputs.sha256 > "$out/verified-inputs.txt"
cd "$out"
if test "$rc" -ne 0; then exit "$rc"; fi
sha256sum job.id native-returncode.txt native.stdout native.stderr timing.json > outputs.sha256
sha256sum --strict -c outputs.sha256
