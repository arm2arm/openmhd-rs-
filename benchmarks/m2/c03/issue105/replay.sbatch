#!/bin/bash
set -euo pipefail
campaign=$1
archive=$2
cd "$campaign"
sha256sum --strict -c binary.sha256
sha256sum --strict -c replay-inputs.sha256
py=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
driver="$campaign/source/target/release/examples/m2c-c03-initial"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export OPENMHD_ISSUE105_VARIANT=baseline OPENMHD_ISSUE105_AUDIT=1 RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
cd qualified/baseline
test -s archive-parity.json
cmp baseline32.trace baseline-off.trace
cmp baseline32.ckpt baseline-off.ckpt
"$py" -B "$campaign/rebind_replay.py" "$archive/seg-002.ckpt" baseline32.ckpt "$campaign/binary.sha256" archive-final-replay.ckpt
srun --exact --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    "$driver" issue105-replay "$SLURM_CPUS_PER_TASK" archive-final-replay.ckpt > archive-final-replay.diagnostics
sha256sum ./*.diagnostics ./*.json ./*.trace ./*.ckpt ./*.stderr > replay-outputs.sha256
touch PASS
