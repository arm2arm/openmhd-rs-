#!/bin/bash
set -euo pipefail
umask 077
here=$PWD
cd ..
source "$here/ohpc.sh"
cd "$here"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
unset PYTHONOPTIMIZE PYTHONPATH
for file in inputs.sha256 binary.sha256 sample.sha256;do
    sha256sum --strict --quiet -c "$file"
done
test "$(mpirun --version | head -1)" = "$(sed -n '3p' toolchain)"
nodes=$SLURM_JOB_NUM_NODES
p=$SLURM_NTASKS
workers=$SLURM_CPUS_PER_TASK
d="sample-$SLURM_JOB_ID"
mkdir "$d"
case "$1" in
    static) args=(./clip irregular "$2" "$workers" narrow) ;;
    retry) args=(./clip retry "$2" "$workers" narrow) ;;
    moving) args=(./driver irregular "$2" "$workers" narrow-sweeps) ;;
    *) exit 2 ;;
esac
srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
    --nodes="$nodes" -n "$p" --ntasks-per-node="$((p/nodes))" --cpus-per-task="$workers" \
    --output="$d/rank-%t.txt" --error="$d/rank-%t.log" \
    python3.12 -B affinity.py "${args[@]}"
python3.12 -B narrow_sites.py "$d" "$1" "$2" "$p" "$workers" "$SLURM_JOB_ID"
sha256sum "$d/record.json"
echo "COMPLETE $SLURM_JOB_ID"
