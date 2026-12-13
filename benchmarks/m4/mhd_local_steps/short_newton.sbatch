#!/bin/bash
# One bounded shared-memory profiling job. Pass the staged folder and Rust cache.
set -euo pipefail

run=$1
cache=$2
cd "$run"
test "$(id -un)" = arm2arm
threads=$SLURM_CPUS_PER_TASK
sha256sum --strict -c inputs.sha256
test "$(gzip -dc source.tar.gz | git get-tar-commit-id)" = "$(cat source.txt)"

export PATH="$cache/toolchain/rust/bin:$PATH"
export CARGO_HOME="$cache/cargo"
export CARGO_TARGET_DIR="$run/target"
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS="$threads"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads" OPENMHD_M4_TIMING=1
test "$(rustc --version)" = 'rustc 1.85.1 (4eb161250 2025-03-15)'

bound() {
    srun --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 "$@"
}

trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > finished.txt' EXIT
mkdir source
tar -xzf source.tar.gz -C source
(
    cd source
    bound cargo build --locked --release -p mhd-vector-pot \
      --features moving-mesh/large-geometry-budget --example m2c-c03-initial
) > build.log 2>&1
driver="$CARGO_TARGET_DIR/release/examples/m2c-c03-initial"
sha256sum "$driver" > binary.sha256
for motion in fixed rigid-rest; do
    argv=(--projected-initial-v1 --dual-energy-v1 --mhd-local-steps-v1
          segment periodic-orszag-tang-v1 64 "$threads" "$motion" 1.0 384 32 "$motion.chk")
    printf '%s\n' "${argv[@]}" > "$motion.argv"
    printf '%s\n' "$(date -u +%FT%TZ)" > "$motion.started"
    bound "$driver" "${argv[@]}" > "$motion.trace" 2> "$motion.stderr"
done
