# Which part of the initial induction error depends on the strip width?

Registered 27 December 2026 UTC after the [initial rates](../RATES.md)
and [time decomposition](../TIME_SPLIT.md). The measured transverse
dependence may come from the discrete curl itself or the factor
multiplying the diagonal of its normal matrix. Separate these terms
at fixed initial conditions. This diagnostic uses no evolution.

## Direct measurement

Repeat the [three initial Alfvén states](../RATES.md), retaining
binary64, periodic cubic cells on N × S × S strips of length one
and width S/N, a = 1/4, γ = 5/3, comoving guide 1/4, unit density,
pressure 0.005 and amplitude 10⁻⁵. Use the same cell-averaged sine,
Cartesian Drift HLLD, linear upwind transport and two-pass
mesh-scaled correction. Do not change the production defaults.

Let C be the assembled shared-face curl and V the diagonal of cell
volumes. Apply A = Cᵀ V C to ψ = (0,0,−sin(2πx)) at cell centres.
Measure λ = (ψᵀ Aψ)/(ψᵀψ), the relative Euclidean residual
‖Aψ − λψ‖/‖Aψ‖ and the mean d and maximum fractional spread of the
z diagonal of A. Use the actual operator and diagonal independently
of the induction measurements. Require λ,d > 0, relative residual
and spread at most 10⁻⁹. At a uniform screen scale s, one correction
retains a fraction sd/(λ + sd) of a defect along Cψ. Correcting
the remainder a second time with the same operator predicts

    f = [sd/(λ + sd)]²,    s = (N S_source²)^(−2/3).

Compare the measured f = (corrected − target)/(raw − target) using
the [signed fundamental biases](../RATES.md). Require a measurable
denominator above 10⁻⁶ in magnitude and absolute agreement within
10⁻⁹. Require finite values and true solver residual at most 10⁻⁹.
Keep the original zero geometry-rate and clock checks. Require the
native raw, target and corrected biases to reproduce the archived
observations to 10⁻¹¹ absolute. An algebraic prediction alone cannot
verify the magnitude of the underlying physical target.

## Two-factor comparison

On (N,S) = (16,4), use only its own scale. On (32,4) and (32,8)
use each strip's native scale and then the other strip's scale on
the same matrix, material and target. The swapped solve uses a
copy with the original sparse coefficients and no cached Fourier
plan. It leaves the accepted state and production operator untouched.

Write b(i,j) for the signed corrected bias at width i/32 with the
scale of width j/32. Compare b(8,8) − b(4,4) along both paths
through the two intermediate observations. Average the two changes
at fixed geometry to attribute the scale effect and average both
changes at fixed scale to attribute the geometry effect. Report
the interaction, the difference between the two scale effects.
A zero total has no fractional decomposition. This intervention
cannot establish how changing the screen affects time evolution,
stability or other modes. Preserve the failed joint refinement
and width decisions. No new wave acceptance rule is introduced.

## Execution

Use one independently scheduled REANA workflow per case, one CPU,
one Rayon and BLAS/OpenMP thread, 1 GiB for Python and 2 GiB for
Rust. Verify the old rate receipts and the legacy width verdicts.
Require formatting and strict Clippy, and build the locked offline
mhd-vector-pot library test harness in Linux release mode with LTO
off and 16 codegen units. Run all four reader controls concurrently
with compare.py and test_compare.py staged together. Use
`python3 -B test_compare.py Screen.test_NAME -v`. Require all four
before launching the three strip measurements together.

Stage the [test harness](../../../../crates/mhd-vector-pot/src/moving3/projection/strips.rs)
as solver. Run `./solver moving3::projection::strips::KEY --exact --nocapture`
for strip_16, strip_32 and strip_32_wide. Archive all receipts, hashes
and stdout. Replay with `python3 -B compare.py rows`. A successful
diagnostic measures the effect of this scale on the initial rate.
It releases no further physical run.
