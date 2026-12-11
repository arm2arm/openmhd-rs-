#!/bin/bash
# Build the verified diagnostic source against Newton's older glibc.
set -euo pipefail

run=$1
cache=$2
cd "$run"
test "$(id -un)" = arm2arm
threads=$SLURM_CPUS_PER_TASK
test "$threads" = 4
sha256sum --strict -c source.sha256
test "$(gzip -dc source.tar.gz | git get-tar-commit-id)" = "$(cat source.txt)"

export PATH="$cache/toolchain/rust/bin:$PATH"
export CARGO_HOME="$cache/cargo"
export CARGO_TARGET_DIR="$run/target"
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS="$threads"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$threads"
test "$(rustc --version)" = 'rustc 1.85.1 (4eb161250 2025-03-15)'

trap 'rc=$?; printf "%s %s\n" "$rc" "$(date -u +%FT%TZ)" > build.finished' EXIT
mkdir source
tar -xzf source.tar.gz -C source
(
    cd source
    srun --ntasks=1 --cpus-per-task="$threads" --cpu-bind=cores --kill-on-bad-exit=1 \
        cargo build --locked --release -p mhd-vector-pot --example m2c-alfven
) > build.log 2>&1
sha256sum target/release/examples/m2c-alfven > binary.sha256
rustc -Vv > rustc.txt
