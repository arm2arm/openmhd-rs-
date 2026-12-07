#!/bin/bash
set -euo pipefail
root=$1
cd "$root"
test "$SLURM_CPUS_PER_TASK" -eq 8
sha256sum --strict -c inputs.sha256
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LC_ALL=C
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
out="$root/output-$SLURM_JOB_ID"
mkdir "$out"
scratch=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/openmhd-fft-${SLURM_JOB_ID}.XXXXXXXX")
printf '%s\n' "$scratch" > "$out/scratch-path.txt"
cp program catalog.txt run_timed.py "$scratch/"
(
    cd "$scratch"
    sha256sum --strict -c <(grep -E '  (program|catalog[.]txt|run_timed[.]py)$' "$root/inputs.sha256")
)
getconf GNU_LIBC_VERSION > "$out/libc.txt"
ldd "$scratch/program" > "$out/ldd.txt"
if grep -q 'not found' "$out/ldd.txt"; then
    exit 1
fi
cd "$scratch"
set +e
srun --ntasks=1 --cpus-per-task=8 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B run_timed.py ./program --time-stages \
    calibrate-compact-cell-averages-mesh-scaled-residual-v1 standing catalog.txt 8 1024 16 \
    > native.stdout 2> native.stderr
rc=$?
set -e
printf '%s\n' "$rc" > "$out/native-returncode.txt"
cp native.stdout native.stderr "$out/"
if test -f timing.json; then
    cp timing.json "$out/"
fi
cd "$root"
sha256sum --strict -c inputs.sha256 > "$out/verified-inputs.txt"
if test "$rc" -ne 0; then
    exit "$rc"
fi
python3 -B review_calibration.py "$out" plan.json
