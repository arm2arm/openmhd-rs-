#!/bin/bash
# Submit one frozen C03 vortex per job using the thread count in its campaign inputs.
# Usage: sbatch run_vortex.sbatch RUN_DIR fixed|rigid-rest
set -euo pipefail

run=$1
motion=$2
case "$motion" in
    fixed|rigid-rest) ;;
    *) exit 2 ;;
esac
cd "$run"
test "$(id -un)" = arm2arm
threads=8
if [[ -f amendment.json ]]; then
    threads=$(/opt/ohpc/pub/apps/python-viz/3.12/bin/python3 -c 'import json; print(json.load(open("amendment.json"))["threads"])')
fi
test "$SLURM_CPUS_PER_TASK" = "$threads"
sha256sum --strict -c inputs.sha256

source_commit=$(cat source.txt)
test "$(gzip -dc ../source.tar.gz | git get-tar-commit-id)" = "$source_commit"
export PATH="/lustre/arm2arm/openmhd-slurm-20261204.cMAsMrnC/toolchain/rust/bin:$PATH"
export CARGO_HOME=/lustre/arm2arm/openmhd-slurm-20261204.cMAsMrnC/cargo
export CARGO_NET_OFFLINE=true CARGO_TARGET_DIR="$run/target" CARGO_BUILD_JOBS="$SLURM_CPUS_PER_TASK"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
python=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3

bound() {
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 "$@"
}

printf '%s %s %s\n' "$SLURM_JOB_ID" "$motion" "$(date -u +%FT%TZ)" > started.txt
mkdir source
trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.tmp; mv finished.tmp finished.txt' EXIT
tar -xzf ../source.tar.gz -C source
cmp freeze_v1.json source/benchmarks/m2/dual_energy/freeze_v1.json
test "$(rustc --version)" = 'rustc 1.85.1 (4eb161250 2025-03-15)'
{
    rustc -Vv
    cargo --version
    "$python" -V
    uname -sm
} > environment.txt
if [[ -f binary-input.sha256 ]]; then
    sha256sum --strict -c binary-input.sha256
    driver="$run/m2c-c03-initial"
else
    (
        cd source
        bound cargo build --locked --release -p mhd-vector-pot \
            --features moving-mesh/large-geometry-budget --example m2c-c03-initial
    ) > build.out 2> build.err
    driver="$CARGO_TARGET_DIR/release/examples/m2c-c03-initial"
fi
sha256sum "$driver" > binary.sha256
argv=(--projected-initial-v1 --dual-energy-v1 evolve periodic-orszag-tang-v1 64 "$threads" "$motion" 1.0 6144)
printf '%s\n' "${argv[@]}" > argv.txt
code=0
start=$SECONDS
export TIMEFORMAT=$'wall_seconds=%3R\nuser_cpu_seconds=%3U\nsystem_cpu_seconds=%3S'
# Time the solver on the compute node. Keep solver stderr separate from Bash's
# timing output and preserve its exit status through srun.
solve() {
    bound bash -c '{ time "${@:2}" 2>&3; } 3>&2 2>"$1"' bash "$run/timing.txt" \
        "$driver" "${argv[@]}" 2> evolution.err
}
if [[ -f amendment.json ]]; then
    solve | "$python" ../guard_prefix.py "$motion" "$run" || code=$?
    if [[ -f difference.json ]]; then
        # The guard has closed the pipe to this solver. Stop its campaign peer.
        peer=fixed
        [[ "$motion" = fixed ]] && peer=rigid-rest
        if [[ -s "../$peer/job-id.txt" ]]; then
            scancel --user=arm2arm --name="dual-fast-$peer" "$(cat "../$peer/job-id.txt")"
        fi
    fi
else
    solve > trace.txt || code=$?
fi
if [[ ! -s timing.txt ]]; then
    printf 'srun_wall_seconds=%d\nsolver_cpu_seconds=unavailable\n' "$((SECONDS - start))" > timing.txt
fi
printf 'exit_status=%d\n' "$code" >> timing.txt
if ! sha256sum trace.txt evolution.err timing.txt > outputs.sha256 && (( code == 0 )); then
    code=1
fi
exit "$code"
