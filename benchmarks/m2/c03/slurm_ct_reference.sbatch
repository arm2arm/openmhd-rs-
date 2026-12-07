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
df -PB1 "$scratch" | awk 'NR == 2 && $4 >= 8589934592 { ready = 1 } END { exit !ready }'
work=$(mktemp -d "${scratch%/}/openmhd-c03-ct.XXXXXXXX")
trap 'rc=$?; printf "scratch=%s returncode=%s\n" "$work" "$rc"' EXIT
cp -- inputs.sha256 slurm_ct_reference.sbatch "$work/"
cp -R -- input "$work/input"
cd "$work"
sha256sum --strict -c inputs.sha256
export LC_ALL=C OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
status=0
srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B input/slurm_ct_reference.py input > launcher.stdout 2> launcher.stderr || status=$?
if ((status == 0)) && [[ ! -s verified.json ]]; then
    status=17
fi
printf '%s\n' "$status" > returncode.txt

publish=$(mktemp -d "$stage/.reference-output.XXXXXXXX")
mkdir "$publish/output"
files=()
for name in returncode.txt launcher.stdout launcher.stderr verified.json \
    cycle-zero/{result.json,review.json,run.log,initial.tab.gz} \
    review-inputs/cycle-zero-origin.json \
    evolution/{result.json,review.json,run.log,initial.tab.gz,endpoint.tab.gz}; do
    if [[ -f $name ]]; then
        files+=("$name")
        cp --parents -- "$name" "$publish/output/"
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
