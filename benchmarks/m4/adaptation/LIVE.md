# Transported gravity during adaptive MPI timesteps

20 December 2026 UTC · M4 · #15

## Control and candidate

Keep the [original experiment](DENSITY.md), including the missing
two-rank pending transfers at the half-box cut. For this comparison
place the fast gas population at initial generator x < 0.25, found in
an earlier one-block placement test. That changes the gas clock
distribution. It leaves the particle sample, density, pressure, magnetic
field, physical units, mass thresholds, Peano–Hilbert cut algorithm,
force bins and all four gas windows per block unchanged. First
extend the uncorrected 8³ assignment to 16 blocks. Compare it with
an opt-in [transported volume assignment](volume/transport/PLAN.md)
at the **same quarter-box gas clocks**.

At a synchronized mass edit compute gas node masses from the current
transported weights. Prepare the replacement mesh and fit to the old
node masses together. Reject the edit if the fit fails, any relative
node mass error exceeds 1e−12 or an owner cannot be anchored. Preserve
the previous time ceilings, pending ID allocation and selection epoch
on rejection. Carry the accepted factors, centroid positions, windings,
fit block and persistent IDs across restart. At each of the five
samples per block evaluate these factors relative to the most recent
edit, including when a block has no edit. Use the same assignment for
deposition, transpose gathering and energy. Continue to hold **pair
forces** over their own dyadic intervals.

## Protocol

Build the release example with Rust 1.85.1. Use the same executable
throughout each serial, MPI and changed-rank checkpoint comparison.
Run `adaptive-mpi serial|rayon-N|THREADS new|STATE owner-density-LAW-CLOCK-STOP OUTPUT`.
For one process use `serial` or `rayon-N` with the desired team size N.
The numeric THREADS argument initializes MPI. The earlier serial runs in
this archive remained serial regardless of their CPU allocation. Setting
`RAYON_NUM_THREADS` does not put the driver inside a team. Keep their
repeatability and MPI evidence separate from worker-count validation.
The original law omits `LAW-`. Use `quarter` for uncorrected and
`live8` for transported 8³. Clocks are `mixed` and `fine`. Stops
are `one`, `half` and `end` for 1, 8 and 16 complete blocks.
Check both serial force clocks and compare the mixed one-block state
to the four-rank run across two nodes before continuation. Include
one-block `live4` and `live16` controls for the same gas inventory.
Repeat those cases with different Rayon thread counts. Require the
same checkpoint bytes for each grid. Vary only the PM resolution in
this comparison. A difference from plain volume assignment measures
sensitivity to the fitted weights, without a force accuracy verdict.

Compare 16-block mixed serial, two-rank and four-rank runs and
the all-fine serial gravity control. Continue the mixed eight-block
two-rank checkpoint on four ranks. Require full mixed checkpoint bytes
and every block diagnostic to match the serial path. Check owner
coverage on all four ticks of every gas window, equality of send and
receive counts and positive transfers of pending registers separately
for each MPI segment. Check the two-rank prefix against the direct
two-rank owner traces. Require the same four-rank owner records after
restart. Reject attempts to change the gravity law, PM mesh, force
clock or saved owner identities at restart.

Keep all [original physics checks](DENSITY.md#tests). Require at least
two merges and two splits, zero-duration combined energy jumps below
1e−12 per fitted edit, peak absolute mass-weighted force component
below 1e−10 and the same 1e−10 mechanical budget per block. Record
both energy sums with signs and the three divergence diagnostics
independently. The FIT record gives the zero-based block, grid side,
iteration count, relative node mass residual, largest component of
the net force over five weighted samples and the gas and particle RMS
acceleration differences versus uncorrected volume weights on the
same closing state. Compare these last fields using fresh forces.

The gravity and geometry catalogues are replicated. These tests cover
a short nonexpanding trajectory. They cannot establish a converged
force, long-time conservation, a valid collapsing magnetized cloud or
a speedup from distributed gravity.

## Reproduce both trajectories

Use the repository root, an MPI environment that supports Slurm job
steps across two nodes, Rust 1.85.1 and Python 3.12. Choose an unused
output directory on shared storage. `OPENMHD_SLURM_MPI` selects the Slurm
MPI plugin and defaults to `pmix_v4`. Check the 23 planned allocations
in [run_live.py](run_live.py) before submitting. Pass `--partition NAME`
when the site's default partition is unsuitable.

```sh
d=benchmarks/m4/adaptation
pkg=apps/openmhd-mpi/Cargo.toml
export CARGO_TARGET_DIR="$PWD/target/live-mpi"
cargo build --release --locked --manifest-path "$pkg" --example adaptive-mpi
cargo test --release --locked --manifest-path "$pkg" --example adaptive-mpi
python3 -B "$d/test_live.py" -v
out="$PWD/results/paired-gravity"
mkdir -p "$(dirname "$out")"
python3 -B "$d/run_live.py" "$out" --driver "$CARGO_TARGET_DIR/release/examples/adaptive-mpi"
```

Once every Slurm job has finished successfully, check the fresh
checkpoints and traces using the exact same executable.

```sh
python3 -B "$out/reject_live.py" "$out/driver" "$out/live/pilot/result"
python3 -B "$out/verify_live.py" "$out" --driver "$out/driver" > "$out/review.json"
```

The original uncorrected run used a separate quarter-box build based
on the earlier example before the new command-line option existed.
The archive reader binds each series to its own executable fingerprint.
A fresh run selects the two laws in the same binary. A one-block
uncorrected control connects the two formats through the physical
records. The reader never treats a changed binary as restart-compatible.

## Independent checks

[The reader](live_checkpoint.py) checks the stored hashes, gas and
particle IDs, mesh clock, force bins selected by the run, model,
native totals and last fit epoch. The gas reference in the checkpoint
includes the impulse and work of previous kicks. To check the
gas-plus-particle momentum independently, [reconstruct the initial
periodic cells](live_initial.py) by clipping cubes with bisector
planes and integrate each cell with a tetrahedral fan. The particles
start at rest. For the short trajectory compare each fitted centroid
to its own generator in the unwrapped chart. Children can be born in
a neighboring periodic image.

## Measurements on 20 December 2026

The [23-run archive](../../../tests/reference/m4_adaptation/7d8a28da67/live-traces.zip)
contains the job records, logs, native states and independently
reduced `review.json`. The uncorrected runs were 6318–6326. The
transported-weight comparison and connecting controls were 6330–6343.
Job 6493 checked all files on nnewl2. Both quarter-box schedules
made the same three merges and eleven splits over 16 blocks. Two
blocks had no edit. Gas grew from 64 to 72 cells. The table gives
changes in mechanical plus deposited potential energy, in code units.

| Mixed gravity | Sum at edits | Largest absolute edit | Sum during evolution |
| --- | ---: | ---: | ---: |
| Volume assignment | +2.616373e−3 | 6.34954e−4 | −6.622394e−8 |
| Transported fit | −3.896883e−14 | 8.72636e−14 | −4.987235e−8 |

For both gravity clocks the largest fitted edit magnitude was below
8.75e−14. The maximum node residual was below 9.95e−13 and all fits
took at most 81 iterations. The all-fine fitted run accumulated
−4.02456e−14 at edits and −4.98723e−8 during integration.
No secular error bound follows from this short interval.

| Mixed segment | Gas transfers | With pending flux |
| --- | ---: | ---: |
| Two ranks, first eight blocks | 160 | 80 |
| Two ranks, full | 364 | 212 |
| Four ranks, full | 868 | 516 |
| Four ranks, second eight blocks from two ranks | 492 | 312 |

The counts apply to both laws. Within each law the serial, two-rank,
four-rank and two-to-four endpoints were byte-identical. The fitted
endpoint has SHA-256
`807fea6f7180c1b492b5eeb6961739ffc818d3f874cc4f08a8866021d0dc3304`.
This covers a second fast-cell selection. The original half-box
[prefix miss](DENSITY.md#measured-opening-transient) remains recorded.

### Limits

At the end of the first block, the RMS acceleration difference
between fitted and volume assignment on the same state **increased**
under PM refinement. The gas values at 4³, 8³ and 16³ were 0.00891,
0.02730 and 0.04571. Particle values were 0.00462, 0.01215 and
0.02117. A reference force comparison is still required. Each of the
cell least-squares, arithmetic-face and limited-face magnetic divergence
maxima exceeded 1e−10 in all 48 samples per schedule. Peak values were
0.01433, 0.02185 and 0.02124 in field per box length. Sustained
adaptation through collapse, fully local geometry, force accuracy and
magnetic convergence remain open.

### Replay

From the repository root, using the Python 3.12 standard library,
run `python3 -B benchmarks/m4/adaptation/test_live_archive.py -v`.
The [test](test_live_archive.py) pins the archive digest before
extraction, reruns the independent reader and checks the physical
limitations as well as the restart and migration counts.
