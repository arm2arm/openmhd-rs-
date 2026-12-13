#!/bin/bash
#SBATCH --job-name=omh-move-test
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=48
#SBATCH --time=00:20:00
#SBATCH --mem=64G
#SBATCH --output=move-test-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check "$1.sha256"
export CARGO_HOME="$PWD/clock-cargo" CARGO_TARGET_DIR="$PWD/target-motion"
export RUST_TEST_THREADS=8 RAYON_NUM_THREADS=1
cat "$1-revision"
rustc --version
cargo --version
cargo test --manifest-path "$1-source/Cargo.toml" --release -p mhd-vector-pot --lib --locked --offline --jobs 40 moving3::local_steps:: -- --nocapture
echo COMPLETE "$SLURM_JOB_ID"
