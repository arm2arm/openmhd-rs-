# Adaptive Voronoi cells in periodic 3D MHD

13 December 2026 UTC · [Test design](README.md) · [Roadmap](../../../docs/ROADMAP.md) · [Issue #13](https://github.com/arm2arm/openmhd-rs-/issues/13)

[Seven REANA runs](../../../tests/reference/m4_adaptation/3616148cd5/comparison.json)
passed the registered split, merge, conservation, time bin, boost,
restart and density error checks on revision `3616148cd5`. The two
[geometry tests](../../../tests/reference/m4_adaptation/e34edc3cd5/checks.json)
and five [solver tests](../../../tests/reference/m4_adaptation/bb0ca53f7e/checks.json)
cover local transfers, affine centroid values on insertion, conflicting
flags, persistent identities and failure recovery.

![Three slices of an irregular periodic Voronoi mesh before insertion, after insertion and after removal, with all ten neighbours' volume contributions](../../../docs/images/adaptive-remap-3d.png)

The first split selects cell 28 by mass. The farthest vertex lies just
across the periodic x boundary. Cell 28 supplies 22.46% of the new cell.
The other nine donors supply the rest. The slice intersects six of the
ten donors. Their volume shares come from the full 3D overlap records.
The dashed line shows the insertion footprint for comparison after
removal, one hydro interval later. Each section uses the measured
generator coordinates in the 3D bisector equation. Colour gives the
cell-average density, with no interpolation across faces.

## Use from Rust

Wrap a synchronized [MovingSteps3](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving.rs)
in [AdaptiveSteps3](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/adaptive.rs).
Reserve a fresh namespace across all gas and particle IDs. The caller
chooses the mass interval, maximum edits per pass and seed. For example,
given the moving solver, a reserved namespace and a positive target mass,

```rust
use mhd_vector_pot::moving3::local_steps::AdaptiveSteps3;

let mut run = AdaptiveSteps3::new(moving, namespace, 1326)?;
while !run.is_finished() {
    if run.is_synchronized() {
        let edits = run.adapt_mass(0.5 * target_mass, 2. * target_mass, 8)?;
        // Persist edits for lineage and resize any external per-owner arrays.
        observe_edits(&edits);
    }
    run.advance()?;
}
```

These example thresholds are caller choices. The registered comparison
deliberately selects one extreme mass per window. For a different
indicator use `adapt_with` and return `CellAction3::{Keep, Merge, Split}`.
An open interval rejects adaptation even if its pending flux happens
to be zero. After any accepted edit, look up fresh handles by persistent
ID. A failed batch leaves the parent, ceilings and allocator unchanged.

Use `write_checkpoint` and `read_checkpoint` on the adaptive wrapper.
Include the external policy and its state in application metadata.
The adaptive record preserves the allocator, priority seed, round,
current ceilings and full moving restart, including in-flight flux.
A bare moving checkpoint cannot restore a retired ID's high-water mark.

## Measured effects

The moving run used a jittered 4³ mesh with a nonuniform vector
potential, ideal gas with γ = 5/3, a uniform mean field and periodic
boundaries. Predictive Lloyd motion and two hydro clocks advanced
the gas for four intervals of 2⁻²⁰ in code units. The physical clock
ended at 2⁻¹⁸. The owner count went 64 → 65 → 64 → 65 → 64.
Both insertions selected the same heavy cell. Each subsequent removal
retired the light new owner. This is a short test of changing the
catalog, with forced alternation between the two decisions.

<!-- replay: python3 tables.py mixed -->

| Mixed run diagnostic | Measurement |
| --- | ---: |
| Cross-bin face exchanges | 1,220 |
| Largest normalized defect in mass, three momenta or energy | 4.45e−16 or less |
| Largest independently reconstructed transfer error on box scales | 2.17e−18 or less |
| Largest relative overlap residual | 5.06e−16 or less |
| Largest relative volume closure error during motion | 1.64e−15 or less |
| Largest component error of the volume mean B | 1.12e−16 or less |
| Minimum density and pressure across saved states | 0.83392 and 0.99786 |
| Largest difference after undoing the boost | 8.89e−16 or less |
| Largest equal-clock versus mixed-clock difference | 7.78e−16 or less |
| Two checkpoint restorations versus uninterrupted trace | Byte identical |

The two restarts occur with a nonempty flux ledger and immediately
after the second insertion. The frame comparisons cover positions,
volumes, density, pressure, velocity, magnetic field and centroid offsets
on the same IDs. The short interval explains why both clocks give
nearly indistinguishable states. It cannot establish temporal order.

The volume-weighted density standard deviation at the endpoint was
0.10800 with edits and 0.11026 without edits. The transfer mixes
neighbours. In particular, inserting and immediately removing a site
preserves the totals but can change the original cells.

<!-- replay: python3 tables.py patch -->

| Maximum density error in the static sine patch | 4³ | 8³ | Coarse / fine |
| --- | ---: | ---: | ---: |
| After insertion | 0.006720 | 0.004299 | 1.56 |
| After removal | 0.011191 | 0.006555 | 1.71 |

Both meshes reproduced all five box totals exactly in the recorded
data. The reference integrates the cut tetrahedra independently of
the Voronoi code. These are two spatial resolutions of the remap only.
No physical time elapses in this comparison.

## Magnetic diagnostics

The solver reconstructs B from transferred A plus the harmonic
background and keeps total energy conservative. Magnetic and thermal
energy can change separately. The [independent operators](../../../crates/mhd-vector-pot/src/operators3.rs)
measure the trace of the cell-centred linear least-squares gradient,
and the volume-normalized oriented face sums with arithmetic and limited
reconstructed fields. For each column take the largest volume-weighted
RMS across the saved frames, in field per box length.

<!-- replay: python3 tables.py divergence -->

| Moving case | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Mixed with edits | 0.003828 | 0.005515 | 0.005711 |
| Mixed without edits | 0.003509 | 0.005151 | 0.005304 |

All three peaks increased with editing. Mean-field agreement does not
imply zero local divergence. The first insertion changed integrated
magnetic energy by +1.048e−6 and the first removal by −1.036e−6.

## Eight repeated cycles

The [three additional REANA controls](../../../tests/reference/m4_adaptation/71d8e975f7/comparison.json)
on `71d8e975f7` use the same Rust library. Each made 16 edits without
advancing the physical clock. The uniform field and gas stayed unchanged.
The sine test measures the energy of the fluctuating field alone, so
a large harmonic background cannot mask changes.

<!-- replay: python3 tables.py cycles -->

| Change from the original sine on the same grid | 4³ | 8³ |
| --- | ---: | ---: |
| Fluctuation energy immediately after insertion 1 | +1.075% | −0.01607% |
| Fluctuation energy after removal 8 | −0.1877% | −0.001711% |
| Relative volume RMS change in B after removal 8 | 0.1617% | 0.008344% |

Each completed cycle slightly damped the sine. The first coarse
insertion temporarily increased its energy. The final RMS change
fell by a factor of 19.4 when doubling resolution. This measures
sensitivity to repeated remapping of the same sampled field. It
does not measure the total error against an analytic MHD evolution.

## Adaptive MPI restart

The [REANA MPICH comparison](../../../tests/reference/m4_adaptation/3616148cd5/mpi.json)
distributed the face evaluations with a weighted Peano–Hilbert curve.
After two half-ticks, 32 cells had pending flux. A two-rank run
matched the serial checkpoint byte for byte. Four ranks then resumed
that checkpoint and performed the next three edits. The direct and
resumed four-rank endpoints both matched serial. The prefix evaluated
1,090 faces, the continuation 7,566, and the direct run 8,656. Counts
include repeated evaluations at different times. This comparison
checks consistency of distributed face work on replicated geometry.

### Balancing face work

The [first two Newton launches](../../../tests/reference/m4_adaptation/3616148cd5/newton-history.json)
are retained. The serial reference on job 1729 exceeded its 180 s
launcher limit. With the limit raised to 900 s, job 1730 reproduced
the serial checkpoint but assigned no faces to ranks 1, 23 and 43
of the 48-rank continuation. The check stopped before the direct run.

The [revised assignment](../../../docs/PARALLEL_HPC.md#balancing-replicated-periodic-mhd-face-work)
can split one producer's ordered face list between ranks. The
[second MPICH comparison](../../../tests/reference/m4_adaptation/6737bf0462/mpi.json)
passed the original gates and a stricter balance check. Every stage
reproduced its serial checkpoint. Counts give the smallest and largest
number of Riemann solves assigned to any rank, summed over that stage.

<!-- replay: python3 tables.py ranks -->

| REANA segment | Sweeps | Earlier assignment | Revised assignment |
| --- | ---: | ---: | ---: |
| 2 ranks to first pending flux | 2 | 532–558 | 544–546 |
| 4 ranks from pending flux | 14 | 1,816–1,972 | 1,888–1,902 |
| 4 ranks from initial conditions | 16 | 2,064–2,256 | 2,160–2,176 |

### Two-node restart on 96 cores

[Newton job 1731](../../../tests/reference/m4_adaptation/6737bf0462/newton.json)
used Open MPI on two nodes. The four-rank prefix reproduced the
serial checkpoint with 32 pending cells after the first insertion.
All 48 ranks of the continuation received work. Their final state
matched both the direct 48-rank result and the one-process reference
byte for byte. All 96 CPU bindings were disjoint within each layout.

<!-- replay: python3 tables.py nodes -->

| Stage | Ranks × threads | Sweeps | Faces | Per rank | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prefix | 4 × 24 | 2 | 1,090 | 272–274 | 58.49 |
| Restart | 48 × 2 | 14 | 7,566 | 154–168 | 249.98 |
| Direct | 48 × 2 | 16 | 8,656 | 176–192 | 260.84 |

One serial rank completed the direct case in 244.01 s. The direct
parallel run was 6.9% slower on this 64–65 cell case. The ranks
received 62,940,896 bytes in the direct exchanges, summed over ranks.
The timing includes process launch. One sample cannot establish a
scaling law. Both geometry and cell state are still replicated.
The [workload record](../../../tests/reference/m4_adaptation/6737bf0462/newton.json)
retains each rank count, the serial and parallel hashes, the toolchain
and the exact source revision.

## Live dark matter

The [adaptive PM controls](GRAVITY.md) measure the discontinuity that
appears when the gas mass is redeposited at a new set of centroids.
They compare this with retaining a fixed set of gas mass carriers.
Both include two local gas clocks and a combined checkpoint.

## Regression coverage

The [locked REANA checks](../../../tests/reference/m4_adaptation/3616148cd5/checks.json)
at `3616148cd5` passed formatting, strict Clippy, 870 workspace tests,
the ten separately executed geometry regressions, debug restart, the
MPI build and 23 standalone MPI tests. The workspace used optimization
level 1 with overflow and debug checks enabled. The five release checks
also [passed on the cycling driver revision](../../../tests/reference/m4_adaptation/71d8e975f7/checks.json).
The [balance revision](../../../tests/reference/m4_adaptation/6737bf0462/checks.json)
passed 872 workspace and 23 MPI tests with the same checks, including
the ten separate geometry regressions. On the [joint MPI revision](../../../tests/reference/m4_adaptation/779654b2bd/checks.json),
the same checks passed with 873 workspace tests and 25 MPI tests.
Its [combined restart](GRAVITY.md#collective-comparison-results)
covers the gas, dark matter and PM sites. The test sets overlap.

## Limits

This is an opt-in implementation for periodic total-energy MHD at
synchronization. Each edit rebuilds the global tessellation, using
[one-site overlaps](../../../crates/moving-mesh/src/three_d/remap.rs)
and a [private MHD trial](../../../crates/mhd-vector-pot/src/moving3/remap.rs).
Product-plane motion, split translation and dual-energy states are
outside this path. Tracers, refinement of distributed owner storage,
magnetic error through long nonlinear collapse and coupled adaptive
64³ gas plus 64³ dark matter still require dedicated work.

The indexed geometry cap is 512 generators by default. The 8³
insertion needs the `moving-mesh/large-geometry-budget` feature, which
allows up to 64³ including new sites. A full 64³ starting catalog has
no spare slot in this profile. Geometry cost and memory must be
measured before increasing the cap.

## Reproduce the comparison

Use Python 3.10+ and NumPy for replay. Pycairo is only needed for the
figure. The export path takes an additional first argument containing
the original workflow receipts and validates the build, inputs,
executable, runtime and outputs before reduction.

```sh
p=benchmarks/m4/adaptation
r=tests/reference/m4_adaptation
python3 -B "$p/verify.py" "$r/3616148cd5"
python3 -B "$p/verify.py" "$r/71d8e975f7"
python3 -B "$p/verify_mpi.py" "$r/3616148cd5"
python3 -B "$p/verify_mpi.py" "$r/6737bf0462"
python3 -B "$p/plot.py" "$r/3616148cd5" docs/images/adaptive-remap-3d.png
```

## Running the examples

Use the workspace root and the locked Rust toolchain for the build
stage. Build the MPI example separately with the MPI installation
that will launch it. The geometry feature provides room for a 513th
cell in the fine sine comparison. The four-cell-per-axis controls fit
the default limit.

```sh
cargo build --locked --release -p mhd-vector-pot --example adaptive-mesh --features moving-mesh/large-geometry-budget
cargo build --locked --release -p cosmology --example adaptive-gravity --features large-geometry-budget
cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml --example adaptive-mpi
```

The [serial REANA runner](run_case.py) stages a single stripped binary
as `driver` and verifies the math library. Pass the mode, cells per
axis, frame or deposition choice, and Rayon thread count. Each row
below belongs to a separate workflow with the corresponding binary.

| Binary | Arguments | Output |
| --- | --- | --- |
| `adaptive-mesh` | `mixed 4 rest 4` | Moving magnetic gas, edits, cells and clock ledger |
| `adaptive-mesh` | `field 8 rest 4` | Eight sine insertion and removal cycles |
| `adaptive-gravity` | `mixed 4 rest 4` | Live particles with cell-centred PM sources |
| `adaptive-gravity` | `mixed 4 retained 4` | Same gravity windows with retained PM sites |

The [MPI runner](mpi_case.py) passes `serial` or the Rayon thread count
per rank, `new` or a checkpoint filename, a stop name, and a fresh
output filename. Set `RAYON_NUM_THREADS=1` for the one-thread MPI
jobs. Use the same binary for the whole chain. Checkpoints bind both
source and executable. The two-rank job produces the input file for
the continuation, which the runner verifies before launching four
ranks. These are the individual child commands for the gas-only chain.

```sh
./driver serial new pending reference-pending
./driver serial new end reference-end
mpiexec -n 2 ./driver 1 new pending prefix
mpiexec -n 4 ./driver 1 prefix end restart
mpiexec -n 4 ./driver 1 new end direct
```

For the [coupled chain](GRAVITY.md#collective-gravity-windows) replace
`pending` with `split` and `end` with `joint`, using separate output
files. The first checkpoint then holds 65 cells after the first
complete pair of gravity kicks. Never mix the two checkpoint families.
