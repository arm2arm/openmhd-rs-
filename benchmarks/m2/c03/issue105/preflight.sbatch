#!/bin/bash
set -euo pipefail
campaign=$1
archive=$2
mode=$3
results=${4:-.}
cd "$campaign"
test "$(id -un)" = "${OPENMHD_JOB_USER:?set the expected job account}"
sha256sum --strict -c binary.sha256
sha256sum --strict -c preflight-inputs.sha256
py=${OPENMHD_PYTHON:-python3}
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset OPENMHD_ISSUE105_VARIANT OPENMHD_ISSUE105_AUDIT OPENMHD_ISSUE105_DIAGNOSTICS OPENMHD_ISSUE105_REPLAY OPENMHD_ISSUE105_INITIAL_WORDS
driver="$campaign/source/target/release/examples/m2c-c03-initial"
fixture=periodic-orszag-tang-v1
initial="$archive/initial.txt"
checkpoint="$archive/seg-002.ckpt"
printf '%s  %s\n' 68ce07bf06d4854eef9ea0739aa693d7258d73ca3db9f09595b97634f0f47696 "$initial" \
  9b5173704c3cce6a5db2620751e860ed2ba6d13da95a577a8cca19de1cdae2d5 "$checkpoint" | sha256sum --strict -c
trial() (
    name=$1
    threads=$2
    variant=$3
    n=$4
    steps=$5
    command=$6
    instrument=$7
    export RAYON_NUM_THREADS="$threads" OPENMHD_ISSUE105_VARIANT="$variant"
    cd "$campaign/$results/$mode"
    if [[ "$instrument" == yes ]]; then
        export OPENMHD_ISSUE105_AUDIT=1 OPENMHD_ISSUE105_DIAGNOSTICS="$name.diagnostics"
    fi
    if [[ "$n" == 8 || "$name" == *32 ]]; then
        export OPENMHD_ISSUE105_INITIAL_WORDS="$name.initial"
    fi
    if [[ "$name" == baseline32 ]]; then
        export OPENMHD_ISSUE105_REPLAY=1
    fi
    printf '%s %s\n' "$name" "$(date -u +%FT%TZ)" >&2
    srun --exact --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
        "$py" -B "$campaign/measure.py" "$name.resources.json" "$driver" --projected-initial-v1 "$command" \
        "$fixture" "$n" "$threads" fixed 1 6144 "$steps" "$name.ckpt" > "$name.trace" 2> "$name.stderr"
    "$py" -B "$campaign/audit_prefix.py" stages "$name.trace" > "$name.stages.json"
    if [[ "$instrument" == yes ]]; then
        "$py" -B "$campaign/audit_prefix.py" diagnostics "$name.diagnostics" "$variant" "$n" > "$name.diagnostics.json"
    fi
    if [[ "$n" == 8 ]]; then
        "$py" -B "$campaign/audit_prefix.py" audit "$name.initial" "$name.trace" > "$name.audit.json"
    elif [[ "$name" == *32 ]]; then
        cmp "$name.initial" <(tail -n +4 "$initial")
        touch "$name.initial-matched"
    fi
)
mkdir -p "$results"
cd "$results"
mkdir "$mode"
case "$mode" in
    baseline)
        for variant in baseline weight-one gas-van-leer; do
            trial "$variant-audit" 8 "$variant" 8 1 audit-segment yes
        done
        trial baseline32 32 baseline 64 4 segment yes
        trial baseline-off 32 baseline 64 4 segment no
        cmp "$mode/baseline32.trace" "$mode/baseline-off.trace"
        cmp "$mode/baseline32.ckpt" "$mode/baseline-off.ckpt"
        "$py" -B "$campaign/audit_prefix.py" match "$mode/baseline32.trace" "$archive/seg-000.out" > "$mode/archive-parity.json"
        OPENMHD_ISSUE105_AUDIT=1 RAYON_NUM_THREADS=32 srun --exact --ntasks=1 --cpus-per-task=32 \
            --cpu-bind=cores --kill-on-bad-exit=1 "$driver" issue105-replay 32 "$checkpoint" > "$mode/archive-final.diagnostics"
        ;;
    weight-one|gas-van-leer)
        trial "$mode-32" 32 "$mode" 64 4 segment yes
        trial "$mode-48" 48 "$mode" 64 4 segment yes
        "$py" -B "$campaign/audit_prefix.py" match "$mode/$mode-32.trace" "$mode/$mode-48.trace" > "$mode/thread-parity.json"
        cmp "$mode/$mode-32.ckpt" "$mode/$mode-48.ckpt"
        ;;
    *) exit 2 ;;
esac
(cd "$mode" && sha256sum ./*.diagnostics ./*.json ./*.trace ./*.ckpt ./*.stderr > outputs.sha256)
touch "$mode/PASS"
