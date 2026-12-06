#!/bin/bash
set -euo pipefail

stage=$1
campaign=$2
stage_sha=$3
cd "$stage"
printf '%s  stage.sha256\n' "$stage_sha" | sha256sum --strict -c -
sha256sum --quiet --strict -c stage.sha256
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset PYTHONPATH
volume=${SLURM_TMPDIR:-/tmp}
case $(stat -f -c %T "$volume") in
    tmpfs|xfs|ext2/ext3) ;;
    *) exit 16 ;;
esac
df -PB1 "$volume" | awk 'NR == 2 && $4 >= 4294967296 { ready = 1 } END { exit !ready }'
scratch=$(mktemp -d "${volume%/}/openmhd-c02-group.XXXXXXXX")
trap 'rc=$?; printf "scratch=%s returncode=%s\n" "$scratch" "$rc"' EXIT
srun --ntasks=1 --cpus-per-task=2 --cpu-bind=cores --kill-on-bad-exit=1 \
    python3 -B replay_c02_grouped_archives.py "$campaign" "$stage" "$scratch"
(cd output; sha256sum -- * > sha256.txt)
rm -r -- "$scratch"
trap - EXIT
