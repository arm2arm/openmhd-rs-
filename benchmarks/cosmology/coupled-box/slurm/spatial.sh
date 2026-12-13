#!/bin/bash
#SBATCH --job-name=omh-spatial
#SBATCH --nodes=2
#SBATCH --nodelist=nnew001,nnew002
#SBATCH --ntasks=4
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=24
#SBATCH --time=00:48:00
#SBATCH --mem=90G
#SBATCH --output=spatial-%j.log
set -euo pipefail
source ohpc.sh
sha256sum --check spatial.sha256
export CARGO_HOME="$PWD/clock-cargo"
export CARGO_TARGET_DIR="$PWD/target-spatial"
out=spatial-$SLURM_JOB_ID
mkdir "$out"
cp spatial-revision "$out/revision"
cat "$out/revision"
rustc --version
cargo --version
pkg=spatial-source/Cargo.toml
export RUST_TEST_THREADS=8
cargo test --manifest-path "$pkg" --release -p cosmology --features large-geometry-budget --lib --example sheet-force --example coupled-box --test periodic_box --locked --offline --jobs 40
cargo build --manifest-path "$pkg" --release -p cosmology --features large-geometry-budget --example sheet-force --locked --offline --jobs 40
strip -o "$out/sheet-force" "$CARGO_TARGET_DIR/release/examples/sheet-force"
sha256sum "$out/sheet-force"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for phase in stop finish; do
    srun --exact --mpi=none --cpu-bind=cores --kill-on-bad-exit=0 --ntasks=4 --ntasks-per-node=2 --cpus-per-task=24 python3 -B spatial.py "$phase"
    echo PASSED "$phase"
done
echo COMPLETE "$SLURM_JOB_ID"
