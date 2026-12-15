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
d="sample-$SLURM_JOB_ID"
mkdir "$d"
for i in 0 1 2;do
    mkdir "$d/$i"
    order=(compact local)
    if [[ "$i" = 1 ]];then order=(local compact);fi
    for mode in "${order[@]}";do
        srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 \
            --nodes="$nodes" -n "$p" --ntasks-per-node="$((p/nodes))" --cpus-per-task=1 \
            --output="$d/$i/$mode-%t.txt" --error="$d/$i/$mode-%t.log" \
            python3.12 -B affinity.py ./driver "$mode" "$1"
    done
done
python3.12 -B geometry_sample.py "$d" "$1" "$p" "$SLURM_JOB_ID"
sha256sum "$d/record.json"
echo "COMPLETE $SLURM_JOB_ID"
