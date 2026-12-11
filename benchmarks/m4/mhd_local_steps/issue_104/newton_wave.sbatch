#!/bin/bash
# Run one frozen wave variant on its assigned Newton cores.
set -euo pipefail

root=$1
family=$2
variant=$3
test "$(id -un)" = arm2arm
threads=$SLURM_CPUS_PER_TASK
test "$threads" = 4
test "$(cut -d ' ' -f 1 "$root/build.finished")" = 0
(cd "$root" && sha256sum --strict -c binary.sha256)
driver="$root/target/release/examples/m2c-alfven"
IFS=- read -r wave resolution motion <<< "$family"
case "$wave" in standing|travelling) ;; *) exit 2 ;; esac
case "$resolution" in 8|16) ;; *) exit 2 ;; esac
case "$variant" in 0|1|2|global) ;; *) exit 2 ;; esac
flags=()
case "$motion" in
    fixed) ;;
    rigid) flags+=(--rigid-rest-frame) ;;
    *) exit 2 ;;
esac
cd "$root/cases/$family/$variant"
sha256sum --strict -c catalog.sha256
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads" MHD104_TRACE=1
unset MHD104_GLOBAL_DENOM MHD104_LOCAL_DENOM MHD104_REPLAY MHD104_MACRO_REPLAY MHD104_UNIFORM_MIDPOINT
if [[ "$variant" == global ]]; then
    export MHD104_GLOBAL_DENOM=65536
else
    export MHD104_LOCAL_DENOM=2048
fi
argv=("${flags[@]}" compare-local-steps-v1 "$wave" catalog.txt "$threads" "$variant")
printf '%s\n' "${argv[@]}" > argv.txt
printf '%s\n' "$SLURM_JOB_ID" "$SLURMD_NODENAME" "$threads" "$(date -u +%FT%TZ)" > started.txt
trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.txt' EXIT
set +e
srun --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
    "$driver" "${argv[@]}" > evolution.stdout 2> evolution.stderr
result=$?
set -e
sha256sum evolution.stdout evolution.stderr argv.txt catalog.txt > outputs.sha256
exit "$result"
