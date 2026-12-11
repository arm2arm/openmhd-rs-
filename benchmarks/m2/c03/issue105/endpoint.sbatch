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
test "$threads" = 32 || test "$threads" = 48
sha256sum --strict -c endpoint-inputs.sha256
sha256sum --strict -c binary.sha256
test "$(cut -d ' ' -f1 binary.sha256)" = "$expected_binary"
test -s qualified/baseline/archive-parity.json
test -f "qualified/$variant/PASS"
driver="$campaign/source/target/release/examples/m2c-c03-initial"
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
unset OPENMHD_ISSUE105_REPLAY
trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.tmp; mv finished.tmp finished.txt' EXIT
{
    printf 'job %s\nnode %s\nthreads %s\nrequested_memory_mb %s\nvariant %s\nbinary %s\n' \
        "$SLURM_JOB_ID" "$SLURMD_NODENAME" "$threads" "$SLURM_MEM_PER_NODE" "$variant" "$expected_binary"
    cat "$campaign/inputs.sha256" "$campaign/team-inputs.sha256" "$campaign/endpoint-inputs.sha256"
} > execution.txt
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
for file in diagnostics.txt resources.json endpoint.ckpt initial-match.txt initial-words.sha256; do
    [[ ! -f "$file" ]] || files+=("$file")
done
sha256sum "${files[@]}" > outputs.sha256
exit "$code"
