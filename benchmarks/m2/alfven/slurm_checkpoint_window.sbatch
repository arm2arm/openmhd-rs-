#!/bin/bash
set -euo pipefail

stage=$1
cd "$stage"
test ! -e output
sha256sum --strict -c inputs.sha256

scratch=${SLURM_TMPDIR:-/tmp}
case $(stat -f -c %T "$scratch") in
    tmpfs|xfs|ext2/ext3) ;;
    *) exit 16 ;;
esac
df -PB1 "$scratch" | awk 'NR == 2 && $4 >= 16106127360 { ready = 1 } END { exit !ready }'
work=$(mktemp -d "${scratch%/}/openmhd-c02-window.XXXXXXXX")
trap 'rc=$?; printf "scratch=%s returncode=%s\n" "$work" "$rc"' EXIT
cp -- "$stage/inputs.sha256" "$stage/slurm_checkpoint_window.sbatch" "$work/"
cp -R -- "$stage/input" "$work/input"
(cd "$work"; sha256sum --strict -c inputs.sha256)
printf 'scratch=%s\n' "$work"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cd "$work/input"
status=0
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B slurm_checkpoint_window.py || status=$?
if ((status == 0)) && [[ ! -s verified.json ]]; then
    status=17
fi
printf '%s\n' "$status" > returncode.txt

# Bind the files that actually closed on local scratch to the shared copy.
publish=$(mktemp -d "$stage/.window-output.XXXXXXXX")
mkdir "$publish/output"
files=()
for name in returncode.txt linked.txt stdout.gz stderr.txt result.json checkpoint.json checkpoint.bin \
    review.json pair-records.gz verified.json; do
    if [[ -f $name ]]; then
        files+=("$name")
        cp -- "$name" "$publish/output/$name"
    fi
done
sha256sum -- "${files[@]}" > "$publish/output/sha256.txt"
(cd "$publish/output"; sha256sum --strict -c sha256.txt)
mv -T --no-clobber "$publish/output" "$stage/output"
test ! -e "$publish/output"
rmdir "$publish"
if ((status == 0)); then
    cd "$stage"
    rm -r -- "$work"
    trap - EXIT
fi
exit "$status"
