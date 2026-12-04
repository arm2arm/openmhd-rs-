#!/bin/bash
set -euo pipefail

stage=$1
task=$SLURM_ARRAY_TASK_ID
case "$task" in
    0|1) ;;
    *) exit 2 ;;
esac
cd "$stage"
case_dir="$stage/cases/$task"
test ! -e "$case_dir/verified.json"
sha256sum --strict -c inputs.sha256

scratch=${SLURM_TMPDIR:-/tmp}
case $(stat -f -c %T "$scratch") in
    tmpfs|xfs|ext2/ext3) ;;
    *) exit 16 ;;
esac
df -PB1 "$scratch" | awk 'NR == 2 && $4 >= 16106127360 { ready = 1 } END { exit !ready }'
work=$(mktemp -d "${scratch%/}/openmhd-c02-residual.XXXXXXXX")
trap 'rc=$?; printf "scratch=%s returncode=%s\n" "$work" "$rc"' EXIT
cp -- inputs.sha256 replay.py replay.sbatch runtime-proof.json "$work/"
cp -R -- runtime source "$work/"
mkdir "$work/cases"
cp -R -- "$case_dir" "$work/cases/$task"
(cd "$work"; awk -v prefix="cases/$task/" '$2 !~ /^cases\// || index($2,prefix)==1' inputs.sha256 |
    sha256sum --strict -c -)
printf 'scratch=%s\n' "$work"
export PYTHONPATH="$work/source" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cd "$work/cases/$task"
status=0
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B "$work/replay.py" "$work" || status=$?
if ((status == 0)) && [[ ! -s verified.json ]]; then
    status=17
fi
printf '%s\n' "$status" > returncode.txt

publish=$(mktemp -d "$case_dir/.segment-output.XXXXXXXX")
files=()
for name in linked.txt stdout.raw stderr.txt checkpoint.bin program catalog.txt previous.bin returncode.txt verified.json; do
    if [[ -f $name ]]; then
        files+=("$name")
        cp -- "$name" "$publish/$name"
    fi
done
sha256sum -- "${files[@]}" > "$publish/output.sha256"
(cd "$publish"; sha256sum --strict -c output.sha256)
# The verifier's receipt becomes visible after the files it authenticates.
for name in output.sha256 "${files[@]}"; do
    mv -T --no-clobber "$publish/$name" "$case_dir/$name"
    test ! -e "$publish/$name"
done
rmdir "$publish"
if ((status == 0)); then
    cd "$stage"
    rm -r -- "$work"
    trap - EXIT
fi
exit "$status"
