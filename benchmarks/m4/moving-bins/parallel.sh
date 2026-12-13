#!/bin/bash
#SBATCH --job-name=omh-move-mpi
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:28:00
#SBATCH --mem=94G
#SBATCH --output=move-parallel-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check "$1.sha256"
cat "$1-revision"
out=move-parallel-$SLURM_JOB_ID
mkdir "$out"
{ rustc --version; cargo --version; mpirun --version | head -1; } > "$out/toolchain"
pkg="$1-source/apps/openmhd-mpi/Cargo.toml"
cargo build --manifest-path "$pkg" --release --example moving-bins-mpi --locked --offline --jobs 40
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-bins-mpi"
sha256sum "$out/driver"
python3 -B move-parallel.py "$1" "$out"
echo COMPLETE "$SLURM_JOB_ID"
