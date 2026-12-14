# Gas predictors on the moving reconstruction stencil

14 December 2026 UTC · [Plan](PLAN.md) · [Face and output comparison](../halo/README.md) · [Clock weights](../balance/README.md)

**Five two-node cases reproduced the serial result at all 128 ticks.**
On 48 ranks the new predictor sent 50.9% fewer bytes. Over a full run
including checkpoint validation, measured nonlocal traffic fell from
126.3 to 99.0 MiB. Wall time rose from 10.72 to 11.01 s, and peak
memory per rank increased slightly in every comparison. Keep this
path opt-in. The tests cover fixed face incidence and prescribed time
caps on at most 512 cells.

## Which cells does a rank need?

Call `MovingSteps3::distribute_stencils(&layout, Some(policy))` on
the [sparse layout](../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs).
Every mixed window uses the same synchronized load check as
`distribute_routed`. The two drivers charge 2ᵇ scheduled commits in
time bin b. They evaluate the 15% threshold at the start of the window
and use zero migration cost for its replicated parent. The solver
also allows a forced redistribution while flux is pending.

At each intermediate tick the [plan](../../../../../crates/mhd-vector-pot/src/moving3/stage/stencil.rs)
uses the current face geometry and the actual Riemann partition.
A rank keeps the following gas predictions.

1. Its own cells, including passive cells waiting to close.
2. Both adjacent cells for each incident face, to sample physical flux
   tensors and integrate moving volumes and areas.
3. For each assigned solve, both reconstruction stencils. This includes
   pressure-ratio neighbours, linear slope fallback, wide cell-average
   data, compact gradient inputs and any Cartesian line used by the face.

A cell sends one seven-double row per distinct remote recipient. The
first two values are the ordinal and tick. The other five are the
mass, momentum and energy integrals at that time. A repeated neighbour
or periodic self-image still contributes all its original numerical
incidences. Local slots index compact gas and face polynomial arrays.
Only an owner writes its cell's ledger. The geometry, producer and
subscription indices still scale with the global catalogue.

## Keeping the same floating-point sums

The [predictor](../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict.rs)
packs vector potential and cleaning scalar into one checksummed block
per producer. Every rank still needs them for the moving curl and
projection. The block contains a rank, tick and count. The agreed owner
list determines the order. The receiver checks the envelope, dimensions
and every field value before using it. At synchronization the five gas
integrals join that block to publish the complete parent. All pending
face contributions must agree with the posted state then.

The five budget totals must use posted transfers, including on slow
cells. The predicted state also determines bulk velocity, the auxiliary
grid and pressure and density minima. Each owner sends these inputs
in a 12-double row to a single rank. The receiving rank cycles with
the tick index within the window. It folds the totals in the original
order, applies the same origin shift, and deposits velocities in
permanent-ID order. It broadcasts the summary and up to 64 grid
values with three components each. Each rank reconstructs the same
Hermite jets. The transient field is used only for stage sampling.

This preserves the original arithmetic across changes of communicator.
The receiving rank still holds a full reduction input for that tick.
A nonlocal projection, the common magnetic prediction, the synchronized
state and global geometry remain scaling limits. The experiment leaves
the solver defaults, EOS, face scheme, timestep rules and restart
format unchanged.

## Measurements

The [fixtures](../README.md#two-node-measurements) use periodic
binary64 ideal MHD in a unit cube, γ = 5/3, unit magnetic permeability
and no gravity. Four mixed windows end at 1/512 for the 8³ wave and
plane-constrained gas and at 2⁻¹⁹ for 4³ irregular gas. Both gas
trajectories use a single Lloyd correction limited to 0.1 times the sound
speed. Each comparison uses one thread per MPI rank on two nnewl2 nodes.
The wave with switching caps reverses the fast half after two windows.
The four-level wave has 16 ticks per window, the others four.

The tables compare the two uninterrupted runs at the larger rank count.
Both route the face results to incident ranks and alternate the single
checkpoint writer every tick. The reference gathers all predicted gas
rows. The tables show reference → stencil values. Gas counts are maxima
over ranks and intermediate ticks. At synchronization all ranks hold the full parent.

| Job | Case | Pending restart | Peak gas rows | Predictor MiB | Advance MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 2129 | Irregular Lloyd gas | 2 → 8 | 64 → 64 | 1.00 → 0.88 | 4.16 → 4.04 |
| 2130 | Wave, switched caps | 4 → 16 | 512 → 369 | 17.02 → 9.04 | 40.33 → 32.34 |
| 2131 | Plane Lloyd gas | 4 → 12 | 512 → 257 | 12.48 → 6.03 | 29.91 → 23.46 |
| 2132 | Wave, four levels | 6 → 14 | 512 → 346 | 59.00 → 31.91 | 120.74 → 93.66 |
| 2133 | Wave, switched caps | 4 → 48 | 512 → 223 | 53.52 → 26.28 | 119.77 → 92.53 |

| Job | Serial wall s | MPI wall s | MPI advance s | Peak MiB per rank |
| --- | ---: | ---: | ---: | ---: |
| 2129 | 222.13 | 230.39 → 231.49 | 222.34 → 223.54 | 176.4 → 177.7 |
| 2130 | 6.53 | 9.36 → 9.34 | 5.94 → 5.94 | 205.0 → 206.1 |
| 2131 | 4.82 | 7.37 → 7.45 | 4.25 → 4.31 | 211.8 → 212.2 |
| 2132 | 24.65 | 28.49 → 28.59 | 23.91 → 23.96 | 207.6 → 208.8 |
| 2133 | 6.48 | 10.72 → 11.01 | 6.24 → 6.46 | 210.6 → 212.6 |

The [auditor](verify.py) reconstructs the bytes received on all ranks.
It counts packet framing, magnetic blocks, gas and reduction halos,
ordered summaries and face and rate exchanges. Advance excludes output,
file digests and manual migration. Agreement hashes and protocol traffic
are excluded. Wall time includes launch, per-tick checks and file
output. Advance time is the maximum per-rank sum of advance calls. Peak
memory is Linux VmHWM including MPI. The irregular case ran independent
segments on separate Slurm steps. The other comparisons ran each pair
in sequence. Treat timings as single observations on shared nodes.

## Evidence and bounds

In job 2133 the intermediate predictor needed at most 223 gas rows
per rank. The predicted gas exchange took 5.29 MiB, the ordered
reductions 1.68 MiB and the common field and synchronization blocks
19.31 MiB. Gathering cell rates and the synchronized flux map still
took 61.60 MiB, or 66.6% of the advance payload. On the irregular
4³ mesh at least one rank needed every gas row. That run saved just
2.9% of advance traffic.

Workload checks and partitions agreed with the reference. Each
uninterrupted run made four decisions including the initial cut.
Only the two switched cases redistributed existing cells. In both
cases the third window doubled the peak scheduled closes on the
previous assignment. At 48 ranks the new cut moved 496 of 512 cells
to a different owner at synchronization and reduced the peak from
32 closes to 16. The synchronized parent was already present on each
rank, so this change required no migration payload.

Both the uninterrupted runs and the pending restart at tick two
matched every serial diagnostic and native digest. A separate control
migrated cells with pending flux at the first fine close of each window.
The final files matched serial byte for byte. Density and pressure
stayed positive. The maximum relative volume closure error was
7.82 × 10⁻¹⁴ or less, conservation error at most 6.90 × 10⁻¹⁵ and
projection residual at most 9.99 × 10⁻¹². The registered limits were
10⁻¹², 10⁻¹⁰ and 10⁻⁹ respectively.

[Job 2134](../../../../../tests/reference/m3_moving_owners/918c947999/images.json)
used the [independent reader](../halo/check_images.py) to compare
pending and final images across three driver builds. It verified the
two SHA-256 envelopes before excluding the two build IDs and their
enclosing checksums. Every other byte agreed within each group. This
offline check leaves the same-build restart requirement in place.

The [four-rank fault test](../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
in job 2127 removed gas and reduction inputs, damaged a magnetic block
and damaged the ordered summary. A failure confined to one rank stopped
all ranks. Each retry reproduced serial from the preserved state. The
test also repeated the previous face, migration and writer controls.

| nnewl2 job | Code and test profile | Passed | Ignored |
| --- | --- | ---: | ---: |
| 2125 | Workspace at `e52e05f712`, Rust 1.85.1, test profile with opt-level 1 | 914 | 10 |
| 2128 | Release `mhd-vector-pot` library | 163 | 0 |
| 2126 | MPI at `918c947999`, Rust 1.97.1, Open MPI 5.0.10, release all targets and features | 25 | 0 |

## Reproduce

From the repository root, replay the compact traces with Python 3.10
or later. This checks both partitions, rank placement, writer traffic,
cell closes, stencil and reduction counts, diagnostic values and
common checkpoint digests. The [archive](../../../../../tests/reference/m3_moving_owners/918c947999/checks.json)
stores hashes of the complete images. To repeat the byte comparisons
keep the raw files from fresh runs.

```bash
tools="$PWD/benchmarks/m4/moving-bins/owners/stencil"
python3 -B "$tools/test_stencil.py" -v
python3 -B "$tools/verify.py" tests/reference/m3_moving_owners/918c947999/*.json.gz
```

For the 16-rank comparison use a fresh allocation of two Slurm nodes
with eight tasks and 48 GiB per node, one CPU per task and PMIx v4.
The driver source precedes the [launcher](run.py) at `b89c200f80`.
Use the same binary for all segments in one job.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
out=$(mktemp -d "$PWD/results-stencil-XXXXXXXX")
rev=918c947999b91f40280aa0a6af8529bc40da0fa3
git archive --prefix=source/ "$rev" Cargo.toml Cargo.lock rust-toolchain.toml crates apps docs/galaxy/fixtures | tar -xf - -C "$out"
export CARGO_TARGET_DIR="$out/target"
cargo build --locked --release --manifest-path "$out/source/apps/openmhd-mpi/Cargo.toml" --example moving-owners-mpi --example moving-face-faults
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-owners-mpi"
git rev-parse "$rev" > "$out/revision"
cp benchmarks/cosmology/planar-gas/slurm/affinity.py "$out/"
{ rustc --version; cargo --version; mpirun --version | head -1; } > "$out/toolchain"
tools="$PWD/benchmarks/m4/moving-bins/owners/stencil"
(cd "$out" && python3 -B "$tools/run.py" wave switch 4 16)
python3 -B "$tools/verify.py" --pack "$out/archive" "$out/case-$SLURM_JOB_ID"
```

For the other comparisons use a separate job per case. Set the
allocation to the larger rank count for `wave switch 4 48`,
`gas mixed 4 12` and `wave deep 6 14`, split evenly across the nodes.
For `irregular mixed 2 8 --parallel` reserve 17 tasks per node for
concurrent Slurm steps. Each of the five steps requests 6 GiB per
participating node. The restart reuses the prefix allocation.
For the fault test launch the release `moving-face-faults` example
with four tasks split evenly between the nodes and
`srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1`.
To compare a previous build run
`python3 -B "$tools/../halo/check_images.py" old/case-N new/case-M`.
