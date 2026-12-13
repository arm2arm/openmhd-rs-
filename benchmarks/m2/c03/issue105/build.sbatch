#!/bin/bash
set -euo pipefail
cd "$1"
test "$(id -un)" = "${OPENMHD_JOB_USER:?set the expected job account}"
sha256sum --strict -c inputs.sha256
test "$(gzip -dc original-source.tar.gz | git get-tar-commit-id)" = dea3a7c4c3fc00e6823184422c6573a63faa9703
mkdir source
tar -xzf original-source.tar.gz -C source
export PATH="$2/toolchain/rust/bin:$PATH"
export CARGO_HOME="$2/cargo" CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS="$SLURM_CPUS_PER_TASK"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
{
    rustc -Vv
    cargo --version
    uname -sm
} > environment.txt
cd source
git apply ../diagnostics.patch
git apply ../variants.patch
rustfmt --edition 2024 --config skip_children=true --check crates/mhd-vector-pot/{src/moving3.rs,src/moving3/stage.rs,examples/m2c-c03-initial.rs}
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 \
    cargo build --locked --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --example m2c-c03-initial
cd ..
sha256sum source/target/release/examples/m2c-c03-initial > binary.sha256
