# Field transport on the moving scaling grids

14 December 2026 UTC · [M2 wave accuracy](../../../../../../docs/ROADMAP.md) · [Initial control](../initial/README.md) · [Scaling run](../PLAN.md)

The local divergence on 16³ was larger than on 8³ even before
motion. Measure the error at the same physical time on **the actual
moving cells**. Separate the discrete divergence of the analytic
cell means from the additional error of the numerical field.

## Registered comparison

Use the [switching wave](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
and the serial path of the [two-node test](../README.md). Binary64,
ideal gas with γ = 5/3, pressure 0.1, density one and magnetic
permeability one in a periodic unit cube, no gravity. Use the
travelling circular Alfvén wave with unit guide along (1,2,3) and
amplitude 0.1. Use the existing projected initialization, compact
cell averages, mesh-scaled correction and prescribed mesh velocities.
No new physical tolerance or change to the integrator.

* Compare 8³, 16³, 24³ and 32³ through t = 1/512. Use four equal
  windows in the rest frame, then eight windows to halve the step.
  At 8³ and 16³ also run four windows with both gas and mesh boosted
  by (1, −1/2, 1/4). Use the same binary for every case.
* Cells with initial x below 1/2 take half steps through t = 1/1024.
  Switch the two sets of ceilings at the synchronized midpoint.
  Require the expected two equal populations throughout, four ticks
  per window, half the cells committed on tick two, all on tick four,
  pending gas after tick two and none at synchronization.
* Measure at 0, 1/2048, 2/2048, 3/2048 and 4/2048. Record volume,
  centroid, generator position, conserved integrals, thermodynamic
  pressure, magnetic field and the three divergence arrays for the
  numerical field and the analytic volume means. Undo the translation
  when comparing with the wave and undo the boost on momentum.
  Verify the native wave quadrature against separable integration.
* For each axis j the generators in the rest frame are
  a + t vⱼ sin(2πa), a = (i+1/2)/N, v = (0.06,0.05,0.04).
  Construct lifted periodic midplanes between adjacent generators.
  On the resulting rectangles of widths h and centers c the exact
  average of the harmonic is exp(2πi(k·c + √14 t)) times
  ∏ sinc(π kⱼ hⱼ), with sinc(x) = sin(x)/x. Check every moved cell
  against these bounds. A generator or centroid point sample alone
  cannot establish the volume-average error.
* Independently reconstruct the linear field fit (six face
  neighbours, intercept, area weights), arithmetic face flux and
  extrema-limited face flux per unit volume. Retain the signed
  integral, peak, unweighted RMS for comparison with the two-node
  archive, and volume-weighted RMS. Report RMS of the pointwise
  difference between the two divergence arrays for each operator.
  The limited operator is nonlinear. Do not commute it with subtraction.

## Checks and execution order

Build and lint the locked example first. Require analytical controls
for phase, periodic seams, rectangular fits, limited faces, and
rejection of corrupted records before running the new trajectories.
Use one independent job per case, four workers for N ≤ 16 and eight
above, with single-threaded BLAS. Prefer nnewl2, then REANA.

1. Run the four-window rest controls at 8³ and 16³ concurrently.
   Require positive thermodynamics, finite state, exact clock counts
   and complete coverage. Preserve the scaling limits of 1e−12 for
   geometric conservation, 1e−10 for budget components and 1e−9 for
   projection residuals. Require agreement with the archived serial
   divergence peaks, unweighted RMS and integrals to 1e−10 absolute
   at all four synchronized times. Use the earlier 8³–32³ initial
   measurements as separate controls to 2e−12 absolute.
2. Require generator and centroid agreement within 2e−12 absolute,
   relative volume agreement within 2e−12, analytic field agreement
   within 2e−12, and all pointwise divergence replays within 1e−10.
   Check the volume-weighted mean field, total mass, energy and
   momentum within 1e−10 of the initial totals. Check both face-flux
   divergence integrals within 2e−12 of zero. The least-squares trace
   need not have zero integral on a nonuniform grid.
3. After both controls pass, submit their half-step and boost checks
   together with the four-window 24³ and 32³ cases. Only a passing
   four-window run releases its own eight-window comparison. Record
   every stop. Compare the boosted and rest fields in the same frame
   to 1e−8 absolute. Keep adverse spatial and temporal trends.

The final time covers only √14/512 of a period. This measures smooth
deforming motion with fixed incidence. Full-period transport, irregular
topology changes and distributed geometry have separate gates.
