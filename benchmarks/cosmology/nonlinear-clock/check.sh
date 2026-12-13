#!/bin/bash
#SBATCH --job-name=omh-clock
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=48
#SBATCH --time=00:55:00
#SBATCH --mem=118G
#SBATCH --output=clock-check-%j.log
set -euo pipefail
source ohpc.sh
export CARGO_HOME="$PWD/clock-cargo"
pkg=$1-source/Cargo.toml
out=clock-$SLURM_JOB_ID
mkdir "$out"
cp "$1-revision" "$out/revision"
cat "$out/revision"
sha256sum --check clock-input.sha256
export CARGO_TARGET_DIR="$PWD/target-clock-$1"
rustc --version
cargo test --manifest-path "$pkg" --release -p cosmology --lib --test periodic_box --example cosmology-box --locked --offline --jobs 40
cargo build --manifest-path "$pkg" --release -p cosmology --example cosmology-box --locked --offline --jobs 40
strip -o "$out/cosmology-box" "$CARGO_TARGET_DIR/release/examples/cosmology-box"
shift
python3 -B run.py all "$@"
