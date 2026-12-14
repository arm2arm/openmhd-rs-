# Rank-local quadratic fits on a moving mesh

14 December 2026 UTC · [Plan](PLAN.md) · [Measured results and hashes](../../../../../../tests/reference/m3_moving_owners/0b1a472c02/checks.json) · [Earlier scaling study](../README.md)

**Two MPI ranks with eight workers each were fastest at 16 cores.**
They advanced the 16³ wave in 14.95 s. The largest time saving came
on 16 single-worker ranks, where the solver built 73.8% fewer
quadratic fits between synchronizations. Advance time fell from
34.23 to 26.22 s. The 64-cell irregular mesh used all fits in both
modes. Its end-to-end times agreed within 0.002 s in a single pair.

![Advance times and fraction of intermediate quadratic fits avoided for four MPI layouts on two nodes](fits.png)

## Paired timings on two nodes

Each 16³ allocation ran three pairs on the same cores, alternating the
first mode. The table gives the median and range of the largest
per-rank sum of the 16 advance times in each trial. The last column
sums the fits over ranks and intermediate ticks in one trial.

| Ranks × workers | Complete fits (s) | Local fits (s) | Time saved | Fits built |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 15.32 (15.19–15.62) | 14.95 (14.92–15.15) | 2.4% | 98,304 → 78,708 |
| 4 × 4 | 16.36 (16.27–16.62) | 15.35 (15.12–15.42) | 6.2% | 196,608 → 112,626 |
| 8 × 2 | 21.59 (21.52–21.77) | 18.24 (18.24–18.30) | 15.5% | 393,216 → 155,826 |
| 16 × 1 | 34.23 (34.21–34.35) | 26.22 (26.16–26.23) | 23.4% | 786,432 → 206,124 |

The arrows below go from `--window` to `--fits`. Geometry uses the
same maximum-rank convention as advance. Wall time includes launch,
initialization, diagnostics and output. RSS is the largest per-rank
peak over all trials. The aggregate advance payload received by the
ranks was identical in each pair.

| Ranks × workers | Geometry (s) | Wall (s) | Peak RSS (MiB) | Advance payload (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 6.83 → 6.58 | 21.90 → 21.64 | 574.98 → 572.83 | 931.5 |
| 4 × 4 | 9.69 → 8.64 | 23.05 → 22.15 | 570.71 → 561.79 | 1903.2 |
| 8 × 2 | 15.49 → 12.27 | 28.51 → 25.21 | 562.74 → 552.35 | 3017.3 |
| 16 × 1 | 26.77 → 18.92 | 41.59 → 33.45 | 476.71 → 459.22 | 4182.2 |

The 8³ wave control used four ranks with two workers each. Its
intermediate fit count fell from 24,576 to 20,004, with one advance
of 2.70 s and one of 2.65 s. On the irregular Lloyd mesh, each mode
built 3,072 fits. A second run saved a checkpoint with 32 pending
cells at tick two. After restart the other 14 ticks matched serial.
Restoring and launching the resumed segment was expensive. It took
80.63 s end to end for 27.62 s of advance time.

The solver still replicates the geometry catalogue, linear fits,
synchronized operators and rollback state. For this wave at 16 cores,
use two ranks of eight when memory permits. Remeasure after changing
the geometry layout. These short fixed-topology tests leave M3 open.

## Why the answer can stay identical

`MovingSteps3::distribute_fits` is opt-in. The [operator](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
retains the last accepted topology. It rebuilds the quadratic coefficients
on the current mesh in cell order, with the original binary64 arithmetic.
For each rank the support includes

* owned cells and two neighbour rings for the limited donor slopes,
* both endpoints of each face solved on that rank, and
* the stencils contributing to owned transpose columns.

Each rebuilt fit must reproduce the accepted ring count, ordered
periodic sample keys and owner ordinals. The rank agreement occurs
before predictions can be exchanged. Synchronized ticks still use
the full operator. So do paths outside this topological reconstruction,
including possible spectral solves and the low-dissipation transport
option. Solver defaults and restart format are unchanged.

The [registered plan](PLAN.md) uses the [periodic unit cube](../../README.md#two-node-measurements)
in code units, with binary64 states, unit magnetic permeability and an
ideal gas with γ = 5/3. Gravity is off. The wave follows prescribed
motion. The gas follows the flow with one Lloyd correction capped at
0.1 times the sound speed. Each pair holds the [spatial methods](../../../METHOD.md), Peano–Hilbert cuts,
work assignment and transfer sizes fixed between modes. The wave
runs to 1/512 in code units. The irregular gas control runs to 2⁻¹⁹.
Each has four windows of four fine ticks. The wave changes the assignment of
fast cells and moves a cut at the third window. The reported
fit count covers only the 12 intermediate ticks. Each rank still
builds all fits at the four synchronized endpoints.

## Physical checks and failure controls

* The [runner](fit_run.py) compares the physical ticks and native
  endpoint against the serial run of the same executable. For the
  restart it checks the saved digest at tick two and resumes on four
  ranks from two. The [replay](replay_fits.py) reconstructs the pending
  ledger and clock, placement, cuts, transfer counts, support sizes,
  timings and per-rank checkpoints. It also checks the synchronized
  wave divergence records. These use a separate linear least-squares
  trace, arithmetic face means and limited linear face reconstruction.
  See the [earlier measurements](../README.md) for the nonzero local
  divergence and [initial-grid controls](../initial/README.md).
* All three serial traces maintained density above 0.999 and pressure
  above 0.089. The maximum geometric conservation error was below
  3.406e-13, the maximum absolute budget error below 1.279e-14 and
  the largest projection residual below 9.986e-12. The limits were
  1e-12, 1e-10 and 1e-9, respectively.
* Jobs 2333 and 2334 exercised four MPI ranks on both direct and
  relayed exchanges. They rejected disagreement about the selected
  mode and damaged field, row and column messages, retained the parent
  checkpoint after each failure, then matched serial on all four
  retry ticks. The Rust suite also covers empty support, a stale
  parent, a foreign face endpoint and a failed pending-gas trial.
* Job 2346 compared the three [native states](../../../../../../tests/reference/m3_moving_owners/0b1a472c02/images.json)
  to the earlier wave builds in jobs 2314 and 2315 and the gas build
  in 2296. Removing only the two build IDs and enclosing checksums
  left 86,481, 688,594 and 11,214 identical bytes respectively. Within
  the new build the full checkpoint bytes have to match.

## Reproduce the checks

From the repository root, use Python 3.11 or newer. Only plotting
needs Matplotlib.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/fits
python3 -B "$d/test_fits.py" -v
python3 -B "$d/replay_fits.py" > verified-fits.json
python3 -B "$d/plot_fits.py" verified-fits.png
```

Job 2331 used Rust 1.85.1 on `298c8dc126` and passed 936 workspace
tests with 10 ignored. Job 2332 used Rust 1.97.1 and Open MPI 5.0.10
on `0b1a472c02`. Strict Clippy passed for the MPI library, tests and
two examples. Release tests passed for MPI (26), vector potential
(182) and the two selected certified geometry checks.

Job 2347 passed 64 archive checks including eight for this comparison.
It read all 33 native files, regenerated all 11 sanitized traces and
reproduced the reported reductions. The plot used Matplotlib 3.11.2
and has SHA-256 `46afabcb9ca6b9e865f575810fa5d5538c746c4b6d21deddb2121ee2875e5960`.

To repeat the experiment, follow the [Slurm preparation](../README.md#run-another-matrix-on-slurm)
in a fresh directory. Set `rev=0b1a472c02d4fe2444c818f762f4781ffb493d7c`
before archiving. Keep `d` pointing to the parent scaling directory
for that recipe. Stop after stripping `driver`. Run the following in
the campaign directory. Each node needs up to 16 free cores for the
paired layouts, plus up to four workers for a concurrent gas run.

```sh
strip -o faults target/release/examples/moving-face-faults
sha256sum driver faults > binary.sha256
cargo test --manifest-path source/Cargo.toml --release --locked --offline -p mhd-vector-pot --lib
cargo test --manifest-path source/Cargo.toml --release --locked --offline -p moving-mesh --lib oracle::certified
cp "$d/fits/fit_run.py" "$d/fits/submit_fits.py" "$d/fits/fits.sh" .
sha256sum run.py fit_run.py submit_fits.py fits.sh > fits.sha256
python3 -B submit_fits.py "$NODE_A" "$NODE_B"
```

The [submitter](submit_fits.py) uses Slurm success dependencies. Each
[allocation](fits.sh) checks the sealed inputs, binaries and disjoint
core bindings. For a separately staged suite and MPI build, the submitter also
accepts `--afterok` with their two job IDs. Keep the original
paths, placement logs and site setup private. After all 13
jobs pass, collect the sanitized traces in a fresh directory from
the repository root.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/fits
python3 -B "$d/replay_fits.py" new-traces --collect "$CAMPAIGN" > new-fits.json
```
