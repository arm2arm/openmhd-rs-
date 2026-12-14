# When do moving cells change MPI owners?

14 December 2026 UTC · [Plan](PLAN.md) · [Measured records](../../../../../tests/reference/m3_moving_owners/d283611f1a/checks.json) · [Manual migration tests](../README.md)

**Check once at the start of each mixed window.** For the opt-in
`distribute_balanced` session, select the initial owners by the number
of scheduled cell updates. Reuse those owners while the load stays
balanced. In five two-node tests, two changes of the workload justified
a new partition. Both occurred when the fast and slow halves switched.
All 128 serial ticks across the five cases matched on MPI, including
interruptions with outstanding flux and different restart rank counts.

## Cell ownership

A mixed window begins at synchronization. Each cell has a timestep bin
b and will commit 2ᵇ times. The policy charges only these commits.
It counts the actual writes to each rank's cell ledger to check the
forecast. The face solves have their own partition at every distributed
sweep. Gravity is off in these controls.

1. Choose `Curve::PeanoHilbert` on the MPI layout. At startup, or after
   restoring a checkpoint to a new session, take a weighted cut through
   the current generator positions. The rank containing the midpoint
   of a cell's cumulative work interval owns the cell.
2. Keep the last synchronized assignment and a digest of its ordered
   permanent IDs. When the IDs match, count the new workload on that
   assignment. Skip the curve sort if the busiest rank has at most
   115% of the mean work. A different catalogue needs a fresh cut.
3. Otherwise try a new weighted cut. Accept it only if its peak load
   plus the cost of changing owners is strictly lower. Count changes
   at the busiest sender or receiver and multiply by `change_cost` in
   units of cell closes. Compare using integers. A tie keeps the old
   owners. The measured timings never select the partition.
4. Check the owner catalogue, bins and collective inputs across all
   ranks. Preserve the accepted parent on failure. A new cap list
   must be identical across ranks and arrive at synchronization.
   A manual `rebalance()` remains available inside a mixed window.

The [policy](../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/balance.rs)
sets no default threshold. The [example](../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
uses `BalancePolicy3 { imbalance_percent: 15, change_cost: 0 }` because
all ranks still hold the synchronized parent. A change at that point
requires no row exchange. For comparison, the `penalty` run sets the
cost to the largest u32 value. This deliberately suppresses otherwise
beneficial changes. Neither experimental setting is calibrated for
distributed geometry or measured network latency.

## Two-node measurements

All five cases use 512 cells in a periodic unit cube, binary64,
γ = 5/3, unit magnetic permeability and the [existing midpoint
method](../../METHOD.md). Each advances four windows of width 1/2048.
The prescribed oblique wave and plane-constrained Lloyd gas use
the same [initial states](../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
as the manual tests. With two levels, one half has a cap of 1/4096,
the other 1/2048. The switch swaps those caps after two windows.
The four-level wave has 128 cells per bin. No incidence changes occur.

| nnewl2 job | Case | Restart ranks | Peak closes in one window, forced → retained | Forced migration payload | Peak resident MiB per rank, retained |
| --- | --- | ---: | ---: | ---: | ---: |
| 2076 | Wave, two levels | 4 → 8 | 112 → 96 | 225,280 B | 202.7 |
| 2074 | Lloyd gas, two levels | 4 → 12 | 75 → 64 | 270,336 B | 213.1 |
| 2075 | Wave, four levels | 6 → 14 | 144 → 140 | 54,912 B | 208.9 |
| 2073 | Wave, switch | 4 → 16 | 56 → 48 | 292,864 B | 205.5 |
| 2079 | Wave, switch | 4 → 48 | 19 → 16 | 337,920 B | 210.2 |

The forced control starts each window with equal weights and migrates
at the first fine close. It sends 1,181,312 B of ledger rows across
the five direct runs. The retained sessions sent zero mid-window
ledger rows. At the switch, 464 of 512 cells changed logical owner
on 16 ranks, and 496 on 48 ranks. Keeping the old cut under the high
penalty gave 96 and 32 actual closes on the busiest rank. Recutting
reduced these to 48 and 16, exactly the respective means.

| Job | Serial | Forced MPI | Retained MPI | MPI advance alone, forced → retained | Retained MPI received |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2076 | 6.52 s | 9.04 s | 9.19 s | 5.887 → 5.902 s | 41.1 MiB |
| 2074 | 4.88 s | 7.52 s | 7.51 s | 4.271 → 4.284 s | 64.6 MiB |
| 2075 | 24.70 s | 28.65 s | 28.62 s | 23.922 → 23.923 s | 320.4 MiB |
| 2073 | 6.52 s | 9.37 s | 9.30 s | 5.951 → 5.945 s | 88.2 MiB |
| 2079 | 6.48 s | 10.69 s | 10.65 s | 6.233 → 6.199 s | 276.8 MiB |

Wall time includes launch and every checkpoint comparison. Advance
time is the maximum over ranks of the sum of step and explicit
migration times. Received bytes sum the MPI layout's nonlocal packet
and halo counts, including checkpoints. Agreement hashes and protocol
overheads are excluded. Peak resident memory is Linux VmHWM on each
rank, including MPI and test overhead. These are single trials on
shared nodes with one pinned worker per rank. **No speedup is
established.** The synchronized state, geometry, projection and
common-time predictions remain global. The 48-rank case still received
276.8 MiB across all ranks. Reduce these exchanges and measure larger
meshes before choosing a production policy.

## Verification

The solver at `205acb1274` passed 904 locked workspace tests on Rust
1.85.1 in job 2071, with 10 ignored. The MPI example at `d283611f1a`
passed strict Clippy and 25 MPI package tests in release mode in job
2072. The only change between the two revisions was the MPI example.
The [runner](run.py) compares serial, forced, direct and restarted
outputs. It checks the prefix with pending flux at tick 2 against the
serial digest. The switch also checks collective rejection of different
caps and the high-cost control. Every uninterrupted final and resumed
checkpoint was byte-identical to serial. Across all cases the maximum
absolute normalized budget error was below 6.90 × 10⁻¹⁵, relative
volume closure error below 7.82 × 10⁻¹⁴ and projection residual below
10⁻¹¹. Density and pressure stayed positive. This adds no new field
convergence or independent divergence result.

Job 2080 replayed the compact evidence on nnewl2 and rejected twelve
altered controls. Repeat with standard-library Python from the repository root.

```sh
d=benchmarks/m4/moving-bins/owners/balance
python3 -B "$d/test_balance.py" -v
python3 -B "$d/verify.py" tests/reference/m3_moving_owners/d283611f1a/*.json.gz
```

For a fresh run use one two-node Slurm allocation per case with one
CPU per rank and 48 GiB per node. The [runner](run.py) uses the site's
PMIx v4 launch option. For the switch on 16 ranks allocate eight ranks
per node and run the following from the checkout root. Keep the same
executable for every segment.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
out=$(mktemp -d "$PWD/results-balance-XXXXXXXX")
rev=d283611f1ad5bf74ed7487daa843e4720af88e77
git archive --prefix=source/ "$rev" Cargo.toml Cargo.lock rust-toolchain.toml crates apps docs/galaxy/fixtures | tar -xf - -C "$out"
export CARGO_TARGET_DIR="$out/target"
cargo build --locked --release --manifest-path "$out/source/apps/openmhd-mpi/Cargo.toml" --example moving-owners-mpi
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-owners-mpi"
git rev-parse "$rev" > "$out/revision"
cp benchmarks/cosmology/planar-gas/slurm/affinity.py "$out/"
{ rustc --version; cargo --version; mpirun --version | head -1; } > "$out/toolchain"
tools="$PWD/benchmarks/m4/moving-bins/owners/balance"
(cd "$out" && python3 -B "$tools/run.py" wave switch 4 16)
python3 -B "$tools/verify.py" --pack "$out/archive" "$out/case-$SLURM_JOB_ID"
```

Substitute `gas mixed 4 12`, `wave deep 6 14`, `wave mixed 4 8` or
`wave switch 4 48` with the corresponding allocation. The archive
substitutes host ordinals for node names and retains the CPU masks.
