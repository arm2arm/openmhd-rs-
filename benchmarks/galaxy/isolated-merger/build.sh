#!/bin/bash
#SBATCH --job-name=omh-pair-build
#SBATCH --nodes=1
#SBATCH --nodelist=nnew001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=00:20:00
#SBATCH --mem=48G
#SBATCH --output=pair-build-%j.log
set -eu
source ohpc.sh
pkg=pair-source/apps/openmhd-mpi/Cargo.toml
# The supplemental offline archive supplies the root lockfile's dependencies.
python3 -B -m zipfile -e pair-registry.zip "$CARGO_HOME/registry"
cargo test --manifest-path pair-source/Cargo.toml --release --locked --offline --jobs 32 -p cosmology --lib
cargo test --manifest-path "$pkg" --release --example isolated-merger --locked --offline --jobs 32
cargo build --manifest-path "$pkg" --release --example isolated-merger --locked --offline --jobs 32
strip -o pair-sim target/release/examples/isolated-merger
sha256sum pair-sim >pair.sha256
