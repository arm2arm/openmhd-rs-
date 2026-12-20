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
Run `adaptive-mpi serial|THREADS new|STATE owner-density-LAW-CLOCK-STOP OUTPUT`.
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
