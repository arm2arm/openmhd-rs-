#!/bin/bash
#SBATCH --job-name=omh-treempibuild
#SBATCH --nodes=1
#SBATCH --nodelist=nnew001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=00:20:00
#SBATCH --mem=48G
#SBATCH --output=tree-build-%j.log
set -eu
source ohpc.sh
pkg=confirm-source/apps/openmhd-mpi/Cargo.toml
# The MPI workspace uses the staged offline registry.
cargo test --manifest-path "$pkg" --release --example treepm-mpi --locked --offline --jobs 32
cargo build --manifest-path "$pkg" --release --example treepm-mpi --locked --offline --jobs 32
strip -o tree-confirm target/release/examples/treepm-mpi
sha256sum tree-confirm > confirm.sha256
