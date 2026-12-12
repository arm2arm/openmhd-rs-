#!/bin/bash
#SBATCH --job-name=omh-mhd-build
#SBATCH --nodes=1
#SBATCH --nodelist=nnew001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=00:20:00
#SBATCH --mem=48G
#SBATCH --output=face-build-%j.log
set -eu
source ohpc.sh
{ rustc --version; cargo --version; mpirun --version | head -1; } > face-toolchain.txt
pkg=face-source/apps/openmhd-mpi/Cargo.toml
cargo build --manifest-path "$pkg" --release --example drift-reference --example drift-mpi --locked --offline --jobs 32
strip -o face-reference target/release/examples/drift-reference
strip -o face-mpi target/release/examples/drift-mpi
sha256sum face-reference face-mpi >face.sha256
