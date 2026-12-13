#!/bin/bash
#SBATCH --job-name=omh-sheetbuild
#SBATCH --nodes=1
#SBATCH --nodelist=nnew001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=00:20:00
#SBATCH --mem=48G
#SBATCH --output=sheet-build-%j.log
set -eu
source ohpc.sh
pkg=sheet-source/apps/openmhd-mpi/Cargo.toml
cat sheet-revision
rustc --version
cargo --version
mpirun --version | head -1
cargo test --manifest-path "$pkg" --release --features large-geometry-budget --example coupled-box-mpi --locked --offline --jobs 32
cargo build --manifest-path "$pkg" --release --features large-geometry-budget --example coupled-box-mpi --locked --offline --jobs 32
strip -o sheet-mpi target/release/examples/coupled-box-mpi
sha256sum sheet-mpi > sheet.sha256
