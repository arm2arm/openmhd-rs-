#!/bin/bash
#SBATCH --job-name=omh-remnant
#SBATCH --nodes=1
#SBATCH --nodelist=nnew002
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=24
#SBATCH --time=00:55:00
#SBATCH --mem=64G
#SBATCH --output=pair-%j.log
set -eu
source ohpc.sh
pkg=rem-source/apps/openmhd-mpi/Cargo.toml
{
 cargo test --manifest-path rem-source/Cargo.toml --release --locked --offline --jobs 24 -p cosmology --lib
 cargo test --manifest-path "$pkg" --release --example isolated-merger --locked --offline --jobs 24
 cargo build --manifest-path "$pkg" --release --example isolated-merger --locked --offline --jobs 24
 strip -o remnant target/release/examples/isolated-merger
 sha256sum remnant >remnant.sha256
 echo '1322ea664bed10ff5fe178ab02e858770a8776b316696ca7b266eda5586b5fc8  pair-1702/frame-003840.bin' | sha256sum --check
 echo '61e34da2a6be868841acc50f159897167feda496171716279ef05d2ef665886c  pair-1702/frame-003850.bin' | sha256sum --check
} >"build-remnant-$SLURM_JOB_ID.log" 2>&1
base=$PWD
export RAYON_NUM_THREADS=24
evolve() {
 srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 --ntasks=2 --ntasks-per-node=2 --cpus-per-task=24 \
  python3 -B "$base/affinity.py" "$base/remnant" 24 2 "$1" 2 10 0.4 --follow-remnant "$base/pair-1702/$2"
}
mkdir "check-$SLURM_JOB_ID"
cd "check-$SLURM_JOB_ID"
evolve 3850 frame-003840.bin >test.log 2>&1
cmp frame-003840.bin "$base/pair-1702/frame-003840.bin"
cmp frame-003850.bin "$base/pair-1702/frame-003850.bin"
cd "$base"
sha256sum --check remnant.sha256
mkdir "pair-$SLURM_JOB_ID"
cd "pair-$SLURM_JOB_ID"
cp "$base/rem-revision" pair-revision
cp "$base/remnant.sha256" pair.sha256
printf '%s\n' 2 5000 2 10 0.4 >args.txt
evolve 5000 frame-003850.bin
