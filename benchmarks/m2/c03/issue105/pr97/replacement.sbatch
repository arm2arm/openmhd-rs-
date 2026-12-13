#!/bin/bash
set -euo pipefail
campaign=$1
archive=$2
variant=$3
expected_binary=$4
cd "$campaign"
test "$(id -un)" = "${OPENMHD_JOB_USER:?set the expected job account}"
case "$variant" in weight-one|gas-van-leer) ;; *) exit 2 ;; esac
threads=$SLURM_CPUS_PER_TASK
test "$threads" = 16
sha256sum --strict -c replacement-inputs.sha256
sha256sum --strict -c binaries.sha256
test "$(awk '$2 == "bin/pr97" { print $1 }' binaries.sha256)" = "$expected_binary"
for qualified in baseline weight-one gas-van-leer; do test -f "$qualified/PASS"; done
driver="$campaign/bin/pr97"
py=${OPENMHD_PYTHON:-python3}
initial="$archive/initial.txt"
printf '%s  %s\n' 68ce07bf06d4854eef9ea0739aa693d7258d73ca3db9f09595b97634f0f47696 "$initial" | sha256sum --strict -c
result="$campaign/endpoint-$variant-$SLURM_JOB_ID"
mkdir "$result"
cd "$result"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads" OPENMHD_ISSUE105_VARIANT="$variant"
export OPENMHD_ISSUE105_AUDIT=1 OPENMHD_ISSUE105_DIAGNOSTICS="$result/diagnostics.txt"
export OPENMHD_ISSUE105_INITIAL_WORDS="$result/initial.words"
unset OPENMHD_ISSUE105_REPLAY OPENMHD_ISSUE105_PARITY_REPLAY OPENMHD_ISSUE105_PARITY_STATE
trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.tmp; mv finished.tmp finished.txt' EXIT
{
    printf 'job %s\nnode %s\nthreads %s\nrequested_memory_mb %s\nvariant %s\nbinary %s\n' \
        "$SLURM_JOB_ID" "$SLURMD_NODENAME" "$threads" "$SLURM_MEM_PER_NODE" "$variant" "$expected_binary"
    cat "$campaign/inputs.sha256" "$campaign/parity-inputs.sha256" "$campaign/replacement-inputs.sha256"
} > execution.txt
srun --exact --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
    "$driver" --projected-initial-v1 initial periodic-orszag-tang-v1 64 "$threads" fixed > verified-initial.txt
cmp <(tail -n +2 verified-initial.txt) <(tail -n +2 "$initial")
sha256sum verified-initial.txt > verified-initial.sha256
printf '%s\n' "$(date -u +%FT%TZ)" > solver-started.txt
code=0
srun --exact --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
    "$py" -B "$campaign/measure.py" resources.json "$driver" --projected-initial-v1 segment \
    periodic-orszag-tang-v1 64 "$threads" fixed 1 6144 18446744073709551615 endpoint.ckpt > trace.txt 2> evolution.stderr || code=$?
printf '%s\n' "$code" > solver-exit.txt
if [[ -f initial.words ]]; then
    if cmp initial.words <(tail -n +4 "$initial"); then
        sha256sum initial.words > initial-words.sha256
        printf 'exact archived initial cell words\n' > initial-match.txt
    else
        code=1
    fi
fi
if [[ -s trace.txt ]]; then
    sha256sum trace.txt > native-trace.sha256
    gzip -n -1 -c trace.txt > trace.txt.gz
fi
# Retain partial trajectories and diagnostics if positivity or any other solver check stops the run.
files=(execution.txt solver-started.txt solver-exit.txt evolution.stderr trace.txt.gz native-trace.sha256)
for file in diagnostics.txt resources.json endpoint.ckpt initial-match.txt initial-words.sha256 verified-initial.sha256; do
    [[ ! -f "$file" ]] || files+=("$file")
done
sha256sum "${files[@]}" > outputs.sha256
exit "$code"
