# Restarting a moving mesh across MPI layouts

17 December 2026 UTC · [Plan](PLAN.md) · [Archived results](../../../tests/reference/m3_collective_restart/2244a9b5d9/)

On the 8³ Lloyd shear, the median time to resume and finish on
96 MPI ranks fell from **125.46 to 26.09 seconds**. On eight
ranks with two workers each, it fell from **119.80 to 37.66 seconds**.
Both directions satisfied both timing criteria in the plan. Every
resumed run matched the serial calculation from its own executable
at all 14 remaining updates and in the final checkpoint.

## What changes at restart

A moving cell can have a longer timestep than its neighbour. Halfway
through the first window, 128 of the 512 cells had pending fluxes.
Restoring only the positions and cell averages would lose that work.

Previously every MPI rank read the same file and replayed the two
pending ticks in serial before setting up ownership. With the new
[reader](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/restart.rs),
one rank reads the 1,371,222-byte file. It shares the 82,388-byte
sealed parent and 4,154 bytes of clock and motion data. The ranks
agree on both digests. Each rank still rebuilds the complete accepted
mesh. The new owners then replay the ticks on the Peano–Hilbert cut.
The reader compares the reconstructed checkpoint against every
original byte, including the pending registers, before any rank
can use the result. The native format and default reader are unchanged.

The [follow-up comparison](geometry/README.md) uses this collective
reader as the control and divides cell clips and face solves across
ranks during parent reconstruction.

## Measurements on two nodes

The 96 × 1 restarts read the 8 × 2 checkpoint. The 8 × 2 restarts
read the 96 × 1 checkpoint. Both inputs matched byte for byte.
Each pair used separate, consecutive Slurm allocations. The order
reversed for pair 2. The distributed reader was the last rank,
rank zero and the middle rank in turn.

| Resume ranks × workers | Replay | Pair 1 (s) | Pair 2 (s) | Pair 3 (s) | Median wall (s) | Median restart (s) | Peak MiB | Received MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 × 2 | Serial on each rank | 119.802 | 122.313 | 119.353 | 119.802 | 91.322 | 299.8 | 247.38 |
| 8 × 2 | Distributed | 37.708 | 37.658 | 37.558 | 37.658 | 9.364 | 253.8 | 285.40 |
| 96 × 1 | Serial on each rank | 125.457 | 125.836 | 118.629 | 125.457 | 104.810 | 324.3 | 1885.77 |
| 96 × 1 | Distributed | 25.803 | 26.753 | 26.087 | 26.087 | 6.276 | 285.2 | 2193.39 |

| Resume ranks | Read (s) | Parent (s) | Setup (s) | Replay (s) | Verify (s) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 0.00904 | 2.30477 | 0.02536 | 7.01007 | 0.01464 |
| 96 | 0.00892 | 2.33455 | 0.06858 | 3.82340 | 0.01550 |

Wall time includes launch, restart, 14 updates, output and exit.
For each run, restart time is the largest sum of phase times on a
single rank. The phase table uses separate rank maxima, so the entries
need not sum to the restart time. Peak memory is the largest process
high-water mark. Received bytes sum the application counters across
ranks for the run, excluding MPI protocol overhead. All summary
columns give medians across the three trials per layout and reader.

Distributed replay trades communication for less repeated work.
The ranks received 15.37% more data on eight ranks and 16.31% more
on 96 ranks. Replaying the two ticks took more time than rebuilding
the parent in both layouts.

These short runs measure the cost of changing ownership with work in
flight. They do not measure weak scaling or qualify self-gravity,
refinement, arbitrary topology changes or long-term MHD accuracy.
The parent geometry and synchronized state still limit M3.

## Checks and reproducibility

* The [fixture](../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
  uses periodic ideal MHD in a unit cube, γ = 5/3, unit magnetic
  permeability, binary64 and a regularized moving mesh. The 4³ and
  8³ cases run four windows of mixed dyadic clocks to 2⁻¹⁹ and 2⁻²³
  in code units. The pending ledger empties at each synchronization.
* Slurm ran the release build and focused tests, two serial controls,
  a 4³ two-to-four rank restart with 32 pending cells, two rejection
  tests, an uninterrupted 96-rank reference, two 8³ prefixes and all
  twelve timed continuations. The modified file had a changed witness
  and a fresh checksum. Both this file and an out-of-range reader
  stopped without a continuation or output file. The focused tests
  also cover rollback, failed reads, truncation, synchronized input
  and a successful retry.
* The 8³ Slurm serial trajectory matched the earlier
  [first-ring experiment](../../m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md).
  The offline comparison of the two serial files checks both seals
  and executable identities, then compares 86,478 bytes excluding
  the two build fingerprints and the dependent seals.
* The independent MPICH runs on REANA used one rank for each serial
  case, two ranks for each prefix and four ranks with two workers
  for each continuation. Rank 3 read both files. A separate four-rank
  run exercised rejection and retry. The first 8³
  continuation was still queued after 15 minutes. A separate workflow
  ran the identical staged files. Its receipt is in the archive.
* Equality of native bytes applies within a build. Across the two
  builds the 32 serial updates agreed on clocks, counts, minimum
  density, minimum pressure and budget error. The largest absolute
  differences in geometric conservation error and projection
  residual were 4.28 × 10⁻²³ and 5.94 × 10⁻¹⁷ or less, respectively.
  The [tests](test_restart.py) distinguish those measurements from
  the exact same-build replay requirement.

## Repeat the experiment

From the repository root, check the archived measurements with
Python 3 and its standard library. The first command prints the tables.
The second also checks the archive hashes and deliberate alterations.

```sh
python3 -B benchmarks/m3/restart/replay.py
python3 -B benchmarks/m3/restart/test_restart.py -v
```

The measured [solver revision](https://github.com/arm2arm/openmhd-rs-/commit/2244a9b5d9d5bc72b829ab573197efc99a6d8665)
used Rust 1.97.1 and Open MPI 5.0.10 on Slurm. REANA used Rust 1.85.1
and MPICH 4.3.2. The scripts here include the subsequent packaging and review
work. For a fresh two-node Open MPI check, use a shared working
directory, a new output directory and 48 available cores on each
node. Build once and use that binary for the whole sequence.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
    --features large-geometry-budget --example moving-owners-mpi
exe="${CARGO_TARGET_DIR:-apps/openmhd-mpi/target}/release/examples/moving-owners-mpi"
out=$(mktemp -d "$PWD/restart.XXXXXXXX")
flags=$(cd benchmarks/m3/restart && python3 -B -c 'from allocation import FLAGS; print(" ".join(FLAGS))')
read -r -a opts <<< "$flags"
"$exe" serial irregular mixed new end "$out/serial" forced 8
run_layout() {
    local ranks=$1 threads=$2
    shift 2
    mpirun -np "$ranks" --map-by "ppr:$((ranks/2)):node:PE=$threads" \
        --rank-by slot --bind-to core "$exe" "$threads" "${opts[@]}" "$@"
}
run_layout 8 2 irregular mixed new pending "$out/eight" assembly 8
run_layout 96 1 irregular mixed new pending "$out/ninety-six" assembly 8
cmp "$out/eight" "$out/ninety-six"
run_layout 96 1 --restart-reader=95 irregular mixed "$out/eight" end "$out/a" assembly 8
run_layout 8 2 --restart-reader=7 irregular mixed "$out/ninety-six" end "$out/b" assembly 8
cmp "$out/serial" "$out/a"
cmp "$out/serial" "$out/b"
```

Substitute `--time-serial-restart` for `--restart-reader=N` for
the original path with instrumentation. Omit both flags on fresh
starts. The [Slurm schedule](submit.sh) and [launcher](allocation.py)
record the exact order, core bindings and controls. They use
the [earlier rank wrapper](../../../tests/reference/m3_first_ring_keys/ec8e522699/slurm_case.py.txt)
as `case.py` and expect a site environment, checksums and a staged
executable. The [collector](collect.py) keeps node ordinals and
rank data without hostnames or private paths.
