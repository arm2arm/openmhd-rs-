#!/bin/bash
#SBATCH --job-name=omh-volumes
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=96
#SBATCH --ntasks-per-node=48
#SBATCH --cpus-per-task=1
#SBATCH --time=00:15:00
#SBATCH --mem=90G
#SBATCH --output=volumes-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check volumes.sha256
export CARGO_HOME="$PWD/clock-cargo"
export CARGO_TARGET_DIR="$PWD/target-volumes"
out=volumes-$SLURM_JOB_ID
mkdir "$out"
cp volumes-revision "$out/revision"
cat "$out/revision"
rustc --version
cargo --version
pkg=volumes-source/Cargo.toml
cargo test --manifest-path "$pkg" --release -p cosmology --features large-geometry-budget --lib --example sheet-force --example coupled-box --test periodic_box --locked --offline --jobs 40
cargo build --manifest-path "$pkg" --release -p cosmology --features large-geometry-budget --example sheet-force --locked --offline --jobs 40
strip -o "$out/sheet-force" "$CARGO_TARGET_DIR/release/examples/sheet-force"
sha256sum "$out/sheet-force"
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1
srun --exact --mpi=none --cpu-bind=cores --kill-on-bad-exit=1 --ntasks=96 --ntasks-per-node=48 --cpus-per-task=1 python3 -B volumes.py
echo COMPLETE "$SLURM_JOB_ID"
