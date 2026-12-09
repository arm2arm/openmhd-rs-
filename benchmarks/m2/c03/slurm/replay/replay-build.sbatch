#!/bin/bash
# Diagnostic replay of the rigid-rest 64^3 vortex: build the output-only --watch
# driver from the frozen C03 source plus one patch to the example, check fmt and
# strict Clippy, and show on an 8^3 rigid-rest vortex that the new executable,
# with and without --watch, reproduces the registered executable byte for byte.
#   replay-build.sbatch CAMPAIGN TOOLS
set -euo pipefail
C=$1
tools=$2
R=$C/replay-vortex-n64-rigid
cd "$R"
test ! -e source
mkdir source
tar -xzf "$C/source.tar.gz" -C source
(cd source && patch -p1 --no-backup-if-mismatch < "$R/watch.patch")
sha256sum watch.patch source/crates/mhd-vector-pot/examples/m2c-c03-initial.rs > watch-source.sha256
export PATH="$tools/toolchain/rust/bin:$PATH"
export CARGO_HOME="$tools/cargo" CARGO_NET_OFFLINE=true
export CARGO_TARGET_DIR="$R/target" CARGO_BUILD_JOBS="$SLURM_CPUS_PER_TASK"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
test "$(rustc --version)" = "rustc 1.85.1 (4eb161250 2025-03-15)"
bound() {
    srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 "$@"
}
features=(--features moving-mesh/large-geometry-budget)
cd source
bound cargo fmt --all -- --check > ../fmt.out 2>&1; echo "fmt 0" >> ../build.txt
bound cargo clippy --locked --release -p mhd-vector-pot "${features[@]}" --example m2c-c03-initial -- -D warnings > ../clippy.out 2>&1
echo "clippy 0" >> ../build.txt
bound cargo build --locked --release -p mhd-vector-pot "${features[@]}" --example m2c-c03-initial > ../build.out 2>&1
echo "build 0" >> ../build.txt
cd ..
mkdir bin
cp "$CARGO_TARGET_DIR/release/examples/m2c-c03-initial" bin/m2c-c03-watch
sha256sum bin/m2c-c03-watch "$C/bin/m2c-c03-initial" > binaries.sha256
# 8^3 equivalence: registered executable, new executable without and with --watch.
mkdir equivalence
cd equivalence
export RAYON_NUM_THREADS="$SLURM_CPUS_PER_TASK"
args=(segment periodic-orszag-tang-v1 8 8 rigid-rest 1.0 768 6)
bound "$C/bin/m2c-c03-initial" --projected-initial-v1 "${args[@]}" registered.ckpt > registered.out 2> registered.err
bound "$R/bin/m2c-c03-watch" --projected-initial-v1 "${args[@]}" plain.ckpt > plain.out 2> plain.err
bound "$R/bin/m2c-c03-watch" --projected-initial-v1 --watch 4 2 - "${args[@]}" watch.ckpt > watch.out 2> watch.err
cmp registered.out plain.out && cmp registered.ckpt plain.ckpt && cmp registered.ckpt watch.ckpt
grep -v '^WATCH' watch.out > watch.stripped
cmp registered.out watch.stripped
cmp registered.err plain.err && cmp registered.err watch.err
echo "equivalence identical $(grep -c '^STAGE ' registered.out) stages, $(grep -c '^WATCH_CELL ' watch.out) watched cells" >> ../build.txt
sha256sum registered.out plain.out watch.stripped registered.ckpt plain.ckpt watch.ckpt >> ../build.txt
