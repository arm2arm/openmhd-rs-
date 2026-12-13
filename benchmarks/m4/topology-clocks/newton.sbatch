#!/bin/bash
#SBATCH --job-name=omh-topology
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=48
#SBATCH --time=00:55:00
#SBATCH --mem=90G
set -euo pipefail
umask 077
cd "${SLURM_SUBMIT_DIR:?submit from the project root}"
test "${SLURM_CPUS_PER_TASK:?}" -eq 48
test -z "$(git status --porcelain -- Cargo.toml Cargo.lock rust-toolchain.toml crates apps benchmarks/m4/topology-clocks)"
out="$PWD/results/topology-${SLURM_JOB_ID:?}"
mkdir -p results
mkdir "$out"
git rev-parse HEAD > "$out/revision"
rustc -Vv > "$out/toolchain"
cargo -V >> "$out/toolchain"
grep -q '^rustc 1\.85\.1 ' "$out/toolchain"
export CARGO_TARGET_DIR="$out/target" CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=48
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 RUST_TEST_THREADS=12
cargo build --locked --release -p mhd-vector-pot --example topology-clocks
check_filter() {
    local expected=$1 filter=$2 package=$3
    shift 3
    cargo test --release --locked -p "$package" "$@" "$filter" > "$out/$filter.txt"
    grep -Fq "test result: ok. $expected passed; 0 failed" "$out/$filter.txt"
}
check_filter 1 local_event_registers mhd-vector-pot --test m2c_coupled
check_filter 1 source_and_topology_do_not_interrupt mhd-vector-pot --lib
check_filter 1 automatic_event_routing mhd-vector-pot --test m2c_coupled
check_filter 2 polygonal_rates moving-mesh --lib
driver="$CARGO_TARGET_DIR/release/examples/topology-clocks"
sha256sum "$driver" > "$out/binary.sha256"
export RAYON_NUM_THREADS=8
run_group() {
    local spec pid status=0 path field frame
    local -a pids=() logs=()
    test "$#" -eq 6
    sha256sum --check "$out/binary.sha256"
    for spec in "$@"; do
        IFS=- read -r path field frame <<< "$spec"
        logs+=("$out/$spec.log")
        "$driver" "$path" "$field" "$frame" 8 > "$out/$spec.log" 2>&1 &
        pids+=("$!")
    done
    for pid in "${pids[@]}"; do
        wait "$pid" || status=1
    done
    if (( status )); then return 1; fi
    python3 -B benchmarks/m4/topology-clocks/review.py "${logs[@]}" > "$out/$1.json"
}
run_group {smooth,birth,death,cross,shear,offset}-uniform-rest
run_group {chain,fluid}-wave-{rest,sync,boost}
run_group {offset,shear}-wave-{rest,sync,boost}
run_group {lloyd,jitter}-wave-{rest,sync,boost}
sha256sum "$out"/*.log > "$out/traces.sha256"
echo "COMPLETE $SLURM_JOB_ID"
