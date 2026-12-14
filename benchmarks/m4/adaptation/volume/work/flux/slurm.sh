#!/bin/bash
#SBATCH --output=smooth-%j.log
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:12:00
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
cd "$SLURM_SUBMIT_DIR"
here=$PWD
build=$(dirname "$here")
d=benchmarks/m4/adaptation/volume/work/flux
case_name=$1
level=$2
py=$3
key="$case_name-$level"
sha256sum --strict --quiet -c records.sha256
cd "$build"
sha256sum --strict --quiet -c inputs.sha256 binary.sha256 controls.sha256
test "$(cat revision)" = "90b15e9ce7bdc9d6a082b684c65207e043595f8c"
cd ..
source "$build/ohpc.sh"
cd "$here"
test "$SLURM_CPUS_PER_TASK" -eq 4
if test "$level" = 2; then
    sha256sum --strict --quiet -c "$case_name-1.sha256"
    "$py" -B -c 'import json,sys; assert not json.load(open(sys.argv[1]))["entropy_decreases"]' "$case_name-1.json"
fi
test ! -e "$key.txt"
srun --exact --kill-on-bad-exit=1 --cpu-bind=cores --ntasks=1 --cpus-per-task=4 \
    "$build/driver" smooth "$case_name" "$level" 4 > "$key.txt"
grep -Eq '^MATCH [a-f0-9]{64}$' "$key.txt"
"$py" -B "$d/audit.py" "$case_name" "$level" "$key.txt" > "$key.json"
sha256sum "$key.txt" "$key.json" | tee "$key.sha256"
"$py" -B -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["totals"]); assert not r["entropy_decreases"]' "$key.json"
echo COMPLETE "$SLURM_JOB_ID"
