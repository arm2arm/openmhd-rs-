# Cleaning on an irregular moving Alfvén wave

14 December 2026 UTC · [Plan and migration amendment](../../../../benchmarks/m2/alfven/cleaning/PLAN.md) · [Measurements](verification.json) · [Native case pins](cases.json)

**The independently reconstructed cleaning scalar passed at both Heun
stages of all 1,540 intervals in window 36.** Each of the six 8³
trajectories starts at the end of window 35. They cover one interval
of length T/128 in three frames for each wave. The largest absolute
scalar error was below 4.24 × 10⁻²², with a registered limit of
2 × 10⁻¹³. Each solver build supplied 1,576,960 scalar comparisons.
The two builds repeat the same physical cases.

| Wave | Boost index | Steps | Steps with a face change | Faces lost / gained | Max predictor error | Max corrector error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standing | 0 | 257 | 58 | 174 / 174 | 1.19e−22 | 2.12e−22 |
| Standing | 1 | 256 | 251 | 646 / 646 | 2.12e−22 | 1.12e−22 |
| Standing | 2 | 257 | 253 | 885 / 885 | 2.12e−22 | 2.12e−22 |
| Travelling | 0 | 257 | 58 | 174 / 174 | 4.10e−22 | 3.71e−22 |
| Travelling | 1 | 256 | 251 | 646 / 646 | 4.24e−22 | 3.71e−22 |
| Travelling | 2 | 257 | 253 | 885 / 885 | 4.24e−22 | 3.97e−22 |

Face counts compare positive oriented polygon keys at successive
snapshots, including the periodic image. They count 1,124 intervals with
changes. Counts differ across boosts and can include tiny faces at nearly
degenerate configurations. They do not measure topology convergence or
the duration of transient contacts.

## What was measured

The periodic unit cube contains an oblique circular wave with k = (1, 2, 3),
guide k/√14, perturbation amplitude 0.1 and period T = 1/√14 in code
units. The boosts are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3). Gas uses
γ = 5/3 with unit magnetic permeability. The prescribed deformation
uses the rounded chart, resolved limiters and level-eight certified
intervals. Each solver ran on four threads.

The [recorder](../../../../crates/mhd-vector-pot/examples/m2c-alfven.rs)
writes only when `OPENMHD_B01_PREDICTORS` names a new file. Each P row
contains the entity, five gas integrals, three components of A, φ and
three components of B as binary64 words. The [reader](../../../../benchmarks/m2/alfven/cleaning/review.py)
pairs the predictor with the actual endpoint geometry and the old and
accepted states with their native snapshots. It checks the tick sequence,
entity order, finite values, pressure and both Heun formulas.

The [independent fit](../../../../benchmarks/m2/alfven/cleaning/scalar.py)
enumerates periodic centroid images including multiple images near
half a box. It uses a ten-column quadratic and a weighted SVD solve.
The support radius is four cube-root cell volumes. Rows scale by
(1 − |d|²/R²)², giving fourth-power objective weights. The Rust solver
uses an indexed search, exact support comparisons and QR. Here div A
is the trace of the fitted centroid gradient, distinct from any
diagnostic of div B. No physical magnetic divergence claim follows.

Omitting the second-stage divergence or damping would give peak errors
of 9.24e−11 and 3.41e−12. Freezing the whole source or just the radius
gives only 1.19e−14 and 1.80e−21. The latter two errors are below the
decision threshold. Retain the [27-cell controls](../../../../crates/mhd-vector-pot/tests/m2c_coupled/gauge_transport.rs)
that resolve both effects. This window does not qualify a full period,
the complete advective gauge, nonlinear topology changes or a spatial ladder.

## Restart identity and provenance

The reference build uses `d956960aac` plus the example-only recorder.
The current build uses `b8b6fa6e` with that recorder at `dafd11c5`.
Slurm jobs 2444 and 2445 passed eight and ten gauge tests under
Rust 1.85.1. The first attempts, jobs 2446–2457, rejected the original
restart before advancing. Checkpoints bind their source and binary.
The [amendment](../../../../benchmarks/m2/alfven/cleaning/PLAN.md#amendment-after-the-restart-preflight-before-evolution)
preserves this rejection and uses the existing rounded-chart migration.

Jobs 2458–2469 reran the six cases per version. The raw file hashes
changed with the binary. The [comparison](../../../../benchmarks/m2/alfven/cleaning/replay.py)
checks the source and executable fields, lengths and seals. It hashes
the entire endpoint under the original build identity and compares
the complete native stream after restoring the two verified digest
references. Every other byte must match the archived SHA-256. No
comparison output enters a restart. The two instrumented builds also
produced identical predictor streams for every corresponding case.

Jobs 2475–2486 evaluated every interval with one BLAS thread per job.
The archive retains the exact catalog, six original parents, per-step
maxima, per-frame controls, solver and predictor digests and job IDs.
The multi-gigabyte native streams remain on the execution system.
The compact check recomputes coverage and maxima from the saved rows.
Rebuilding gradients requires the native replay below.

The pinned workspace suite passed 940 tests with 10 ignored in job
2487. Job 2489 passed formatting and strict Clippy with Rust 1.85.1.
The node's Rust 1.97.1 separately reported four existing range-loop lints
in unchanged library files in job 2488. The first Python probes found
no NumPy on the compute nodes. Job 2473 passed after staging the
NumPy 1.26.4 wheel privately. Job 2474 passed six reader, stencil and
mutation tests.

### Repeatability of the independent fit

Job 2490 failed an extra check for bitwise equality of the independent
least-squares residuals. Its dependent job did not run. Four predictor
residuals and three frozen-source controls differed in standing frames
1 and 2, by at most 5.30e−23. Rereading identical inputs on matched
CPUs also gave small differences. The exact numerical cause remains
unresolved. The [archive](verification.json) retains both original
measurements and flags `identical_fitted_residuals` as false. It requires
identical predictor streams, extrema, face counts and control decisions.
Jobs 2615 and 2616 verified this record with Python 3.9 and 3.12. No
registered scalar tolerance changed.

### Independent repeat with fixed arithmetic order

The [second fit](../../../../benchmarks/m2/alfven/cleaning/ordered.py)
uses the same periodic quadratic objective. It forms the ten-by-ten
normal matrices and eliminates one column at a time in a fixed order
across the 512 owners. Forming normal equations squares the condition
number. The repeat rejects a matrix with condition number ≥ 10⁴ or a
nonpositive pivot. This is a bounded cross-check for the supplied wave
cells. The primary SVD and its original data remain available.

Both nodes processed all six frames with both recorded solver builds.
The 24 reviews in jobs 2618–2641 agreed exactly on every value in
each frame's interval table. Their maximum absolute error was
2.12e−22. The pass decisions and face counts agreed with the SVD.
Job 2617 ran the seven focused tests. Job 2642 verified the four
records per frame and stored one copy of each table along with four
digests in [ordered.json.gz](ordered.json.gz). The archive checker
reconstructs the four JSON records from the preserved solver receipts
and checks each digest. This establishes repeatability in the tested
environment, without promising identical outputs across hardware or
NumPy versions.

## Repeat from the repository root

Run the compact checks with standard-library Python 3.9 or later.

```sh
bench=benchmarks/m2/alfven/cleaning
python3 -B "$bench/archive.py"
python3 -B "$bench/test_archive.py" -v
python3 -B "$bench/test_replay.py" -v
```

For a native replay use Rust 1.85.1 and Python with NumPy 1.26.4.
Use a fresh scratch directory per case. The example runs the strongest
travelling boost. The other five names are in [cases.json](cases.json).
Each case needs space for about 1.5 GB of native output.

```sh
bench=benchmarks/m2/alfven/cleaning
ref=tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214
name=travelling-2
work=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
gzip -dc "$ref/catalog.txt.gz" > "$work/catalog.txt"
gzip -dc "$ref/$name.bin.gz" > "$work/parent.bin"
cargo build --release --locked -p mhd-vector-pot --features rounded-unit-periodic-chart --example m2c-alfven
python3 -B "$bench/test_scalar.py" -v
python3 -B "$bench/replay.py" target/release/examples/m2c-alfven "$ref/cases.json" "$name" "$work" "$work/run"
python3 -B "$bench/review.py" "$work/run" "$ref/cases.json" "$name" "$work/review.json.gz"
python3 -B "$bench/review.py" --ordered "$work/run" "$ref/cases.json" "$name" "$work/ordered.json.gz"
```

To build the reference variant, export `d956960aac` into a separate
directory and apply only the example diff from `dafd11c5^` to
`dafd11c5` there. Build with the same flags and give that executable
to the current Python scripts. New run receipts and build fingerprints
are specific to the local compilation. Compare the physical digests and
interval measurements separately.
