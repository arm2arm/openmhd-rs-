#!/bin/bash
#SBATCH --job-name=omh-layers
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:15:00
#SBATCH --mem=90G
#SBATCH --output=layers-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check layers.sha256
export CARGO_HOME="$PWD/clock-cargo"
export CARGO_TARGET_DIR="$PWD/target-layers"
out=layers-$SLURM_JOB_ID
mkdir "$out"
cp layers-revision "$out/revision"
cat "$out/revision"
rustc --version
cargo --version
pkg=layers-source/Cargo.toml
cargo test --manifest-path "$pkg" --release -p cosmology --example sheet-force --example coupled-box --locked --offline --jobs 40
cargo build --manifest-path "$pkg" --release -p cosmology --example sheet-force --locked --offline --jobs 40
strip -o "$out/sheet-force" "$CARGO_TARGET_DIR/release/examples/sheet-force"
sha256sum "$out/sheet-force"
srun --exact --mpi=none --cpu-bind=cores --kill-on-bad-exit=1 --ntasks=96 --ntasks-per-node=48 --cpus-per-task=1 python3 -B layers.py
echo COMPLETE "$SLURM_JOB_ID"
