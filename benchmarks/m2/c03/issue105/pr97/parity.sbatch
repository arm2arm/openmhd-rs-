#!/bin/bash
set -euo pipefail
campaign=$1
native=$2
archive=$3
variant=$4
cd "$campaign"
test "$(id -un)" = "${OPENMHD_JOB_USER:?set the expected job account}"
test "$SLURM_CPUS_PER_TASK" = 16
sha256sum --strict -c binaries.sha256
sha256sum --strict -c parity-inputs.sha256
py=${OPENMHD_PYTHON:-python3}
fixture=periodic-orszag-tang-v1
threads=$SLURM_CPUS_PER_TASK
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads" OPENMHD_ISSUE105_VARIANT="$variant" OPENMHD_ISSUE105_AUDIT=1
unset OPENMHD_ISSUE105_INITIAL_WORDS OPENMHD_ISSUE105_REPLAY OPENMHD_ISSUE105_PARITY_REPLAY
fixture_hash=68ce07bf06d4854eef9ea0739aa693d7258d73ca3db9f09595b97634f0f47696
printf '%s  %s\n' "$fixture_hash" "$archive/initial.txt" | sha256sum --strict -c
result="$campaign/$variant"
mkdir "$result"
cd "$result"
run() (
    name=$1
    driver=$2
    shift 2
    export OPENMHD_ISSUE105_DIAGNOSTICS="$result/$name.diagnostics"
    export OPENMHD_ISSUE105_PARITY_STATE="$result/$name.state"
    printf '%s %s\n' "$name" "$(date -u +%FT%TZ)" >&2
    srun --exact --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
        "$py" -B "$campaign/measure.py" "$name.resources.json" "$driver" --projected-initial-v1 "$@" \
        > "$name.trace" 2> "$name.stderr"
)
for mode in control pr97; do
    if [[ "$mode" == control ]]; then driver="$campaign/bin/original-replay"; else driver="$campaign/bin/pr97"; fi
    OPENMHD_ISSUE105_INITIAL_WORDS="$result/fresh-$mode.initial" run "fresh-$mode" "$driver" \
        segment "$fixture" 64 "$threads" fixed 1 6144 4 "fresh-$mode.ckpt"
    cmp "fresh-$mode.initial" <(tail -n +4 "$archive/initial.txt")
    "$py" -B "$campaign/parity.py" rebind "$archive/seg-001.ckpt" "fresh-$mode.ckpt" "$driver" "input-$mode.ckpt"
    if [[ "$mode" == pr97 ]]; then
        proof="$result/normal-fingerprint-guard.log"
        if "$driver" --projected-initial-v1 resume "$fixture" 64 1 fixed 1 6144 1 \
             "$archive/seg-001.ckpt" guard-must-not-exist.ckpt > "$proof" 2>&1; then
            exit 1
        fi
        test ! -e guard-must-not-exist.ckpt
        grep -F '3D restart source or executable fingerprint mismatch' "$proof"
    fi
    OPENMHD_ISSUE105_PARITY_REPLAY=1 run "evolved-$mode" "$driver" \
        resume "$fixture" 64 "$threads" fixed 1 6144 8 "input-$mode.ckpt" "evolved-$mode.ckpt"
    run "native-face-audit-$mode" "$driver" \
        audit-segment "$fixture" 8 "$threads" fixed 1 6144 2 "native-face-audit-$mode.ckpt"
done
"$py" -B "$campaign/parity.py" compare "$variant" "$result" "$native" "$archive" \
    "$campaign/bin/original-replay" "$campaign/bin/pr97" > parity.json
sha256sum parity.json normal-fingerprint-guard.log ./*.diagnostics ./*.resources.json ./*.trace ./*.ckpt ./*.stderr ./*.state > outputs.sha256
touch PASS
