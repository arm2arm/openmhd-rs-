# Short inclined flux tube control for #9

Registered before the first run. This control uses the published geometry
and initial potential with one explicit project EOS. It does not replace
[F02](../advection/COMPACT_FIELDS.md), the [C03 recovery](../c03/RECOVERY.md#drift-28-case-review)
or the earlier failures. Its scope is regular periodic cells with fixed or
rigidly translating generators, one process, global steps and binary64.

## Source and controls

[Springel, Mayer & Pakmor v1, §6.9, equations 109–110 and Figure 15](https://arxiv.org/html/2609.35989v1#S6.SS9)
specify a periodic 1 × 1 × 2 domain with N × N × 2N cells. Gas has ρ = P = 1
and velocity (1,1,2). The tilted orthonormal basis has columns
(2,0,1)/√5, (0,1,0) and (−1,0,2)/√5. Transform to the transverse plane by

```text
x′ = (2x + z)/√5 reduced to the nearest image with period 2/√5
y′ = y reduced to the nearest image with period 1
R  = hypot(x′, y′)
A  = 10⁻³ max(0, 0.3 − R) (−1,0,2)/√5 .
```

The axis passes through the origin. Within the tube, away from the singular
axis and edge, the curl in primed coordinates is 10⁻³ (−y′,x′,0)/R. The
continuum mean squared field is 10⁻⁶ π (0.3)² √5/2 because the transverse
period has area 2/√5. With uniform translation the potential returns at
t = 1. The published runs use N = 16, 32, 64 and 128 through that time.

**Project choices.** Section 6.9 leaves the adiabatic index unspecified.
Use the [C03 ideal-gas convention](../c03/README.md) γ = 5/3 and μ₀ = 1.
Choose [0,1) × [0,1) × [0,2) and N = 16. The [driver](../../../crates/mhd-vector-pot/examples/inclined-tube.rs)
samples A at Cartesian Voronoi centroids and sets the mean field and
cleaning scalar to zero. The initial integrated gas energy is
V [P/(γ−1) + ρ |v|²/2]. The production material constructor adds the
energy V |B|²/2 of its own shared-face curl once. There is no initial
projection onto an analytic target. Record the initial energy bias against
the continuum expression above.

Use `PeriodicMhd3`, the Drift face method `CartesianDriftHlld`,
`MeshScaledResidual` correction and the default topological magnetic
reconstruction and induction transport. The uniform reference velocity is
the initial fluid velocity in the selected frame. Mesh motion and the joint
boost are applied in the laboratory chart. This rectangular lattice does
not meet the cubic-count condition for the direct Fourier projection.
The normal iterative solve can therefore cost more than a cubic run.

| Case | Gas and reference velocity | Generator velocity | Steps |
| --- | --- | --- | ---: |
| `seed` | (1,1,2) | (0,0,0) | 0 |
| `fixed` | (1,1,2) | (0,0,0) | 64 |
| `comoving` | (1,1,2) | (1,1,2) | 64 |
| `boost` | (3,0,2.5) | (2,−1,0.5) | 64 |

The joint shift is C03 boost B1. Set Δt = 1/(64N) = 1/1024, the C03
advection cap. Reject a step above the solver limit. Stop at t = 1/16,
one cell width of x and y travel and two widths in z relative to the
fixed mesh. This short window tests initialization, transport and the
two Figure 15 measurements. It cannot establish full-crossing accuracy,
convergence, general deforming motion or numerical agreement with the figure.

## Preflight and reduction

The dependencies listed by [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
are closed. The [C03 controls](../../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
cover regular fixed and rigid charts. The new box, tube, seed and clock have
their own preflight. Existing gauge and nonlinear moving-mesh failures
remain outside this comparison.

The [independent reader](check.py) uses the Python standard library. The
driver emits centroids lifted by periodic winding, volumes, five conserved
integrals, A, B, three divergence diagnostics and pressure in persistent
owner order. Each frame contains all 8,192 cells. The reader requires the
complete stream at step zero and every eight steps through the specified
endpoint, the exact dyadic times, finite values and no extra data. It
checks lifted positions within 10⁻¹² code lengths, volume 16⁻³ exactly,
positive mass and pressure, and thermal pressure recovered after subtracting
kinetic and magnetic energy within relative 10⁻¹². At t = 0 it requires
exact density and velocity, pressure within 10⁻¹² of unity, the rotated
potential within 10⁻¹² × 10⁻³ in Euclidean norm and positive summed dot
product of the discrete field with the analytic point field. All three
evolutions must reproduce the preflight B values exactly.

Reuse the [C03 physical limits](../c03/FREEZE.md#frozen-limits).

- For each predictor and corrector require positive density and pressure,
  mean-field norm divided by 10⁻³ at most 10⁻⁹, maximum relative geometric
  conservation defect at most 10⁻¹² and projection residual at most 10⁻⁹.
- At each saved frame recompute total mass, momentum, energy and mean B.
  Require the same mean-field bound. The maximum absolute component change
  in the conserved totals divided by the respective initial scales M,
  √(2ME) for each momentum, and E must be at most 10⁻¹⁰. Only the saved
  frames provide independent budget checks.
- Pair fixed and boosted endpoint cells by owner after checking their
  lifted positions. Subtract the boost from fluid velocity by transforming
  conserved momentum and total energy. Report each component's L1 difference
  per volume and the mean pressure difference in absolute value. Apply the
  [C03 tube rule](../c03/review_c03_boost.py) to the mean Euclidean field
  difference divided by 10⁻³, with limit 10⁻³.

At each frame report the Figure 15 diagnostics ⟨|B|²⟩/⟨|B₀|²⟩ and
⟨|2Bz−Bx|⟩/√(5⟨|B₀|²⟩), with B₀ the discrete initial field. The average
is over volume. All cells have equal volume. The endpoint translated-field
L1 error divides the mean vector difference by 10⁻³. Its comparison field
is the stored initial curl shifted cyclically by (1,1,2) cells for the
fixed and boosted runs, and unchanged on comoving owners. Magnetic forces
can produce a small physical departure from passive translation.

Report dimensional RMS divergence in field per code length for the
[three independent operators](../../../crates/mhd-vector-pot/src/operators3.rs)
in order, the trace of the cell least-squares fit, the signed arithmetic
face sum per volume and its limited reconstructed counterpart. The three
divergences, field history and translated errors have no acceptance
threshold. A successful control verifies the stated checks only.

## Execution

Record the revision, build profile, driver SHA-256, workflow IDs and
payload hashes. Run formatting and Clippy before the Linux release build
on Slurm. Disable LTO and use 16 codegen units. Build the example test
binary without executing it locally.

```sh
cargo fmt --check
cargo clippy --offline --locked -p mhd-vector-pot --example inclined-tube -- -D warnings
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo build --offline --locked --release -p mhd-vector-pot --example inclined-tube
cargo test --offline --locked --release -p mhd-vector-pot --example inclined-tube --no-run
```

Run new tests and evolutions only on REANA. Check each binary digest before
use. Stage the reader and its tests together. Run these three preflights
independently with one CPU and 1 GiB each. Here `TEST_BIN` is the release
example test executable from the preceding build.

```sh
"$TEST_BIN" --exact tests::tube_periods_axis_and_return
"$TEST_BIN" --exact tests::tube_curl_has_azimuthal_orientation
python3 -m unittest discover -s benchmarks/m2/inclined-tube -p 'test_*.py' -v
```

After they pass, run the seed and its review. Use four CPU threads and
8 GiB for each driver job, with OpenMP, MKL and OpenBLAS limited to one
thread. Here `DRIVER` is the same release example in all four workflows.

```sh
"$DRIVER" seed 4 > seed.txt
python3 benchmarks/m2/inclined-tube/check.py seed.txt > seed.json
```

Only after a successful seed review, run each of the following three
commands in its own workflow concurrently. Preserve any failed stream.

```sh
"$DRIVER" fixed 4 > fixed.txt
"$DRIVER" comoving 4 > comoving.txt
"$DRIVER" boost 4 > boost.txt
```

Use one CPU and 1 GiB for the joint reduction. The input paths can also
refer to gzip-compressed streams with the `.gz` suffix. The report records
the file digests as supplied. No longer run is authorized by this protocol.

```sh
python3 benchmarks/m2/inclined-tube/check.py seed.txt fixed.txt comoving.txt boost.txt > summary.json
```
