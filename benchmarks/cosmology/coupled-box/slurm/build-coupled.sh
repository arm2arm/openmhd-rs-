#!/bin/bash
#SBATCH --job-name=omh-c2build
#SBATCH --nodes=1
#SBATCH --nodelist=nnew001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=00:20:00
#SBATCH --mem=48G
#SBATCH --output=c2-build-%j.log
set -eu
source ohpc.sh
pkg=c2-source/apps/openmhd-mpi/Cargo.toml
cat c2-revision
rustc --version
cargo --version
mpirun --version | head -1
cargo test --manifest-path "$pkg" --release --example coupled-box-mpi --locked --offline --jobs 32
cargo build --manifest-path "$pkg" --release --example coupled-box-mpi --locked --offline --jobs 32
strip -o c2-mpi target/release/examples/coupled-box-mpi
sha256sum c2-mpi > c2.sha256
