# Static induction rate after the failed wave refinement

Register this isolated diagnostic before executing it. The
[original wave ladder](RESULTS.md) stays failed. The time-step
comparison at N = 16 suggests cancellation. These probes test a
separate question about the spatial rate **without advancing time**.

In the original strips the transverse width 4/N changes. The
[screened curl correction](../../../crates/mhd-vector-pot/src/moving3/projection.rs)
multiplies the diagonal of its normal matrix by a screen scale
(cell volume / total volume)^(2/3). On N × S × S cubic cells this
scale is (N S²)^(−2/3). Increasing N at fixed S therefore changes
the ratio of the screen to the long-wave operator. The original
records lack the uncorrected and target induction rates.

Keep the [original initial state, variables, shape of the mode and
numerical methods](PROTOCOL.md). Run each of these three static cases
independently on REANA using the same locked release build with LTO
off, 16 codegen units, one runtime CPU thread, RAYON_NUM_THREADS=1
and 2 GiB per case. Save stdout and the build and execution receipts.
Use `cargo test --locked --release -p cosmology --test magnetic_expansion -- NAME --exact --nocapture`
or its verified release test binary.

| Name | N | S | Transverse width |
| --- | ---: | ---: | ---: |
| alfven_initial_rate_16 | 16 | 4 | 1/4 |
| alfven_initial_rate_32 | 32 | 4 | 1/8 |
| alfven_initial_rate_32_wide | 32 | 8 | 1/4 |

Sample `PeriodicMhd3::induction_rate_diagnostics` at a = 1/4. There is
no source step, predictor, evolution or endpoint comparison. The exact
derivative of B*_y with respect to τ at fixed a has the cell-average
form

    T(x) = √a Bc_x ε (2π) sinc(π/N) cos(2πx).

B*_y is initially zero, so the expansion source for this component is
also zero. Compare three cell arrays to T, in order of output.

1. The raw curl of the potential rate.
2. The finite-volume induction target.
3. The raw curl plus the curl of the screened correction.

Each `RATE` row prints N, S, three signed biases Σ[(rate−T)T]/ΣT²,
three relative RMS errors and the normal-solve residual. Require
finite values, a positive fundamental for the target and corrected
rates, geometric terms below 10⁻¹⁴ in magnitude, a solve residual at
most 10⁻⁹ and unchanged solver time. The three biases and RMS errors
are measurements, with no new wave acceptance limits.

Subtract the target bias from the corrected bias to measure the
remaining discrepancy after projection. Compare it with the target
bias itself. Then compare both N = 32 strips. If widening the strip
changes only this remaining discrepancy materially, the result
implicates projection. Changes in the raw and target rates would also
require examining stencil and transverse-grid effects. The fixed-width
comparison with N = 16 tests the sign and size of that dependence.
Even agreement at the initial instant cannot certify the later split
update, remove the original failure or justify longer runs.

Use `python3 -B rates.py DIRECTORY` from this folder to compare
`<name>.txt` logs. The [reader](rates.py) checks the solve and reports
both bias differences. The remaining fraction is (corrected − target)
divided by (raw − target) for the signed mode biases. It is undefined
when the raw and target biases coincide.

## Measured initial rates

The [three REANA runs](rates/provenance.json) passed the static checks.
All target amplitude errors were below 1.34 × 10⁻¹². At N = 32, widening
the strip from four to eight transverse cells changed the raw bias by
only 2.5 × 10⁻¹⁷, while the corrected bias changed from −2.317 × 10⁻⁵
to −4.018 × 10⁻⁶. The N = 16 bias at this same physical width was
−1.960 × 10⁻⁵. This shows a dependence on transverse extent in the
correction. It does not measure the effect over the full trajectory.

## Fixed-width follow-up registered 27 December 2026 UTC

The original homogeneous Rust guard compared B* to the comoving guide,
omitting √a from the reference. Recheck all 16 homogeneous endpoints
against the original 10⁻¹⁰ limit on |B* transverse|/(√a Bc_x), retaining
each maximum. Stop before any waves on failure.

If the uniform control succeeds, repeat all four original waves in the
same build. Also run `alfven_32_wide` (64 intervals) and
`alfven_32_wide_half_step` (128 intervals) with 32 × 8 × 8 cells.
Use the same [protocol](PROTOCOL.md), source convention, endpoint, CPU,
memory, binary and individual bounds. This varies only transverse width
or the time step at the same axial resolution. Check the original ladder
separately. For diagnosis, compare joint errors against N = 16 at the
same transverse lengths, with both clocks, and report the factor of two
test in each pair. Require the original 10⁻³ time sensitivity on both
wide fields. These additional comparisons cannot supersede the failed
original ladder or qualify a larger simulation.
