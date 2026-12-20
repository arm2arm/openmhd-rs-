# Evolving distributed cold dark matter with PM slabs

Scope registered before the first multi-rank test. This experiment targets the
synchronized CIC trajectory in the original 50 Mpc/h box. It uses the same
two kicks around a drift in log scale factor as `cosmology-box`, binary64,
flat ΛCDM, periodic boundaries and canonical momentum per mass q = a v_pec.
The FFT grid is divided in planes. Particles stay with the rank reading
their row, ordered by persistent ID. Each deposit is accumulated in serial
order. Mesh interpolation returns only local accelerations. Communication
uses the existing checked slab exchanges. Neither the particles nor the
force mesh are gathered into a full state on a writer.

## Contract

The MPI example accepts the plain synchronized arguments of the serial
example. The CSV on a shared filesystem must be immutable and sorted by
strictly increasing unsigned ID, including across rank boundaries. Use a
fresh directory for every output. Each rank reads the rows starting in its
byte range, then writes its part of every snapshot at the offset obtained
from the ordered lengths. After all writers finish, rank zero renames the
temporary file and atomically updates the index. To restart, provide a
complete indexed snapshot and that snapshot's exact scale factor, the
same cosmology, mesh, cap and remaining output epochs. Preserve the file
digest externally. The CSV carries no model identity. A restart resets the
step and output counters and may change the number of ranks.

The model has no short-range correction, gas, subcycling or particle
migration. The FFT uses at most one owner per plane in each orientation.
Ranks without planes can still own particles. In particular 780 MPI ranks
on a 256³ force grid would leave at least 524 ranks with no FFT planes.
Record load, communication, memory and elapsed time before choosing a
layout. No inference about full-history convergence or halos follows
from reproducing a PM trajectory.

## Required comparisons

1. Check both manifests, the distributed PM regression, the serial example
   and the MPI example. Keep the existing serial reference and historical
   [comparison failures](../../../docs/C1_PERIODIC_DARK_MATTER.md).
2. On allocated cores, run the 29-particle odd-grid comparison with exact
   per-particle position, mass, velocity, canonical momentum, ID, scale
   factor, redshift and step count. Require motion along all axes, a periodic
   crossing, 1, 2 and 4 ranks, a 2 → 4 restart and a serial continuation.
   Check the three-particle 3³ case with an idle rank. Reject malformed or
   unordered input, both duplicate placements and a wrong restart epoch
   before publishing any snapshot. A timeout or launcher failure fails.
3. Only after these pass, compare one step at the original 128³ particle
   resolution with the same-build serial reference. Require identical
   snapshot and index bytes, exact row counts, a change in state, at least
   two ranks, complete FFT work and successful publication on all ranks.
   Retain the timing and per-rank work logs. Stop on any failure.

The 128³ input is the sorted 290,210,425-byte CSV from job 1271, SHA-256
`47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca`.
Use the [original initial conditions and units](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/32ab5c1/box128-log16/result.json)
with L = 50 Mpc/h, 256³ CIC, Ωm = 0.308, H₀ = 100, G = 43.0187083681447,
a = 0.015625 → 0.0156875 and maximum Δ ln a = 0.005. This is a new short
interval. The historical movie used 840 shared steps through a = 1.

## Reproduction on a Slurm compute allocation

Use a compatible MPI and PMIx installation, Python 3.9 or later and the
locked Rust toolchain. Limit OpenMP and BLAS to one worker. Set
`CARGO_TARGET_DIR` explicitly so the separate manifests share the output path.

```sh
set -eu
export CARGO_TARGET_DIR="$PWD/target" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
manifest=apps/openmhd-mpi/Cargo.toml
cargo test --locked --release -p cosmology --test distributed_pm --example cosmology-box
cargo test --locked --release --manifest-path "$manifest" --example cosmology-box-mpi
cargo build --locked --release -p cosmology --example cosmology-box
cargo build --locked --release --manifest-path "$manifest" --example cosmology-box-mpi
bin="$CARGO_TARGET_DIR/release/examples"
python3 -B benchmarks/cosmology/pm-evolution/check_mpi.py \
    --serial "$bin/cosmology-box" --mpi "$bin/cosmology-box-mpi" \
    --launcher 'srun --mpi=pmix_v4 --cpu-bind=cores --exact' --out pm-comparison
```

## Full-resolution restart control

After a passing one-step comparison, read its MPI snapshot 1 on 16 ranks
across two nodes with one worker each. The single-process reference with
16 workers reads the byte-identical single-process snapshot. Require the
saved file SHA-256 from the first comparison for each input and both
republished initial snapshots. Advance from a = 0.0156875 to 0.016 with
the same cap, four additional shared steps. Apply the same complete
snapshot, index, motion, rank and work checks as above. Count the steps
from restart. A failed check stops the experiment. These two intervals
have different lengths and include I/O, so their times cannot measure
strong scaling.

## Matched rank-count measurements

If the two-node restart passes, repeat exactly its input, four-step
interval, two outputs and comparison on a single 48-core node at 16,
32 and 48 ranks with one worker each. Keep the two-node reference and
reuse its verified single-process files. Require the same output digests,
count and byte checks, work totals, requested rank layout and memory
measurements for each launch. Stop on any failure. A single elapsed time
per layout includes MPI launch, reads and writes. The measurements can
guide pilot selection but cannot establish production scaling.
