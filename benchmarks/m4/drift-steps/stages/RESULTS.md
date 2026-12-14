# Two gas clocks with shared magnetic stages

13 December 2026 UTC · [Plan and thresholds](PLAN.md) · [Test record](../../../../tests/reference/m4_drift/20645f8441/checks.json) · #14, #104

**The temporal accuracy check passed. The cost target failed.** The wider
schedule cut the number of face solves by 28.3% on the fixed mesh and
29.1% in the rigid-rest frame relative to the previous mixed schedule.
A synchronized run on each chart was still cheaper and more accurate in
all four fields. Retain the default method.

## What was measured

The solver revision was `20645f84418610c84dcf78b24a42320386aba34c`.
The cases used four Rayon workers per process with one BLAS thread.
The [registered controls](PLAN.md) use the periodic Orszag–Tang vortex in
code units on fixed and rigid-rest grids. The shared rule applies only to
bins zero and one with total energy. No deforming geometry, gravity or
MPI evolution entered these comparisons.

- [Short controls](../../../../tests/reference/m4_drift/20645f8441/short.json).
  All six 8³ cases passed on each platform. With one bin, each build
  recovered its synchronized endpoint exactly. For each chart a restart
  at any of the three interior events reproduced the direct history and
  final checkpoint on that build. The driver rejected mismatched restarts.
  The two builds gave different hashes. The largest absolute difference
  between corresponding components of density, pressure, velocity and
  magnetic field was 4.45 × 10⁻¹⁶ or less. All clock counts agreed.
- [Temporal refinement](../../../../tests/reference/m4_drift/20645f8441/order.json).
  The ten cases across both charts used the same 16³ mesh and t = 1/64.
  For 32 → 64 → 128 intervals, relative volume L1 errors in B against the
  1,024-step reference fell from 1.450 × 10⁻⁶ to 3.609 × 10⁻⁷ to
  8.892 × 10⁻⁸ on the fixed chart. The orders were 2.006 and 2.021.
  The rigid-rest errors were 1.751 × 10⁻⁶, 4.359 × 10⁻⁷ and 1.073 × 10⁻⁷.
  The orders were 2.006 and 2.022. The split was prescribed.
- [Automatic scheduling](../../../../tests/reference/m4_drift/20645f8441/cost.json).
  All 17 cases at 16³ and t = 1/8 passed the physical checks. The
  minimum pressure was 0.04146. The peak normalized budget error was
  1.10 × 10⁻¹³ or less and the largest projection residual was below
  2.64 × 10⁻¹⁴. The largest limited-face divergence RMS was 0.03696.
  The archive also reports the independent cell least-squares and
  face-mean RMS for each case.

## Cost at comparable accuracy

Errors below are percentages of the field norm of the corresponding
8,192-step reference. Each synchronized row is the least expensive
tested control matching or improving all four errors of the wider
schedule. The clock caps 112 and 120 needed one last short step after
binary64 time accumulation. Both stages of that step count toward cost.

| Chart | Schedule | Face solves | Projections | Density | Pressure | Velocity | Magnetic |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | Previous mixed | 4,251,648 | 346 | 0.00474 | 0.00801 | 0.00694 | 0.00756 |
| Fixed | Shared | 3,194,880 | 260 | 0.00522 | 0.00880 | 0.00743 | 0.00795 |
| Fixed | Shared, wider | 3,047,424 | 248 | 0.00485 | 0.00822 | 0.00722 | 0.00732 |
| Fixed | Synchronized, 113 steps | 2,777,088 | 226 | 0.00409 | 0.00718 | 0.00550 | 0.00579 |
| Rigid-rest | Previous mixed | 4,349,952 | 354 | 0.00469 | 0.00809 | 0.00603 | 0.00831 |
| Rigid-rest | Shared | 3,268,608 | 266 | 0.00523 | 0.00888 | 0.00665 | 0.00883 |
| Rigid-rest | Shared, wider | 3,084,288 | 251 | 0.00509 | 0.00868 | 0.00639 | 0.00846 |
| Rigid-rest | Synchronized, 121 steps | 2,973,696 | 242 | 0.00473 | 0.00809 | 0.00529 | 0.00688 |

The wider schedule used 9.7% and 3.7% more solves than those synchronized
controls. Mixed counts come from the event records. Synchronized counts
use the two recorded Heun stages per step and 12,288 faces per stage.
Adding more controls can only lower the cheapest matching cost.
The recorded single timings cannot establish a speedup. In the JSON,
`passed` describes physical checks and `saves_work` is false for every
mixed candidate. Test reduced work on inactive faces next, retaining
the full induction correction and the common-time CFL check.

## Reproduction and limits

Build `cargo build --locked --release -p mhd-vector-pot --example m2c-c03-initial`
at the recorded revision. Use the scripts in this directory from the review
branch. For each key from `selection.eligible(run.jobs(phase))`, create a
separate directory containing the executable named `driver` and a
`case.json` with `key`, `phase`, `source` (full commit), `binary` (executable
SHA-256) and `runner` (run.py SHA-256). Run `python3 run.py` using the
script's full path from that directory. Keep the receipt and compressed
trace. Supply the archived 1,024- or 8,192-step traces named by
`review.original` beside the case directories for order or cost.
Run `python3 review.py CASE_ROOT PHASE --workers 6` for each phase and
`python3 cross.py FIRST_ROOT SECOND_ROOT` for short controls. The repo
stores compact measurements and digests. Native traces and executable
archives are external.

The first MPI example test build at `116b5c3bcd` failed at five outdated
calls in the test harness. The corrected build passed 25 MPI tests on
REANA. The later integration with the gravity transfer changes at
`f4c4845ba7` passed 28 release local-step tests and three example tests.
The integrated workspace passed 898 tests, with 10 ignored.
The physical tables refer to the earlier corrected executable.
