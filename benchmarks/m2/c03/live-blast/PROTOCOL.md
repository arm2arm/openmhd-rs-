# Gas-driven periodic blast on moving coordinate planes

Registered 27 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
before the new REANA runs. The [four-step audit](../README.md#state-dependent-mesh-motion)
and the [frozen regular controls](../FREEZE.md) leave a distinct question.
How do state-dependent cell volumes affect a magnetized shock through
the full blast time? Restrict the motion to three sets of planes with
fixed connectivity. A result here cannot qualify arbitrary moving
Voronoi cells, high resolution, a single-cell explosion or a figure
from the paper.

## Inputs and common clock

Use [the C03 driver](../../../../crates/mhd-vector-pot/examples/m2c_c03/live_blast.rs)
from `eb1ad9b794` with its ordinary features, Rust binary64 and the C03
periodic unit cube. At N = 8 and 16 use regular cell centres, density
1, pressure 100 within radius 1/8 of the centre and 1 outside, a
uniform field 10(1,0,1)/√2, zero rest-frame velocity and ideal gas
γ = 5/3. The hot fraction depends on N. Compare to the independent
[conservative CT archive](../../../../tests/reference/m2c_c03_initial/ct-blast-conservative-db7f8bffba/verification.json)
at the **same N** for both times.

* `seed` requires analytic material and projected initial snapshots
  identical byte for byte. Preserve every face polygon.
* `fixed` holds every site stationary. Use the same projected initial
  data, compact cell averages and mesh-scaled residual as moving runs.
* `planes` recomputes each plane's normal velocity as the old
  volume-weighted mean of the corresponding fluid component every
  step. Use zero Lloyd iterations and no sound-speed cap.
* `boost` repeats planes with a joint gas, generator and reference
  boost b = (2, −1, 1/2). Lift coordinates with their winding numbers.

For j from 1 through 16N set t(j) = 0.02 j / (16N), Δt = t(j) − t(j−1).
Require Δt ≤ the trial limit after refreshing velocities and the
native certified predictor with path image budget 100000. Report the
minimum limit/Δt. No retry with a different clock. Restore the native
midpoint checkpoint and require identical subsequent step records and
final checkpoint bytes. Keep native initial, midpoint and final digests.

## Decisions fixed before execution

1. Require each stage to pass the [C03 limits](../FREEZE.md#every-stage-of-every-run).
   Density and pressure must be positive, the maximum normalized mass,
   momentum or total energy drift ≤ 10⁻¹⁰, normalized mean field drift
   ≤ 10⁻⁹ (field scale 10), projection residual ≤ 10⁻⁹ and geometric
   conservation residual and endpoint volume error ≤ 10⁻¹². Require
   the sum of accepted corrector S21 transfers (geometry, raw and
   screened) to reproduce the integrated magnetic energy change
   within 10⁻¹⁰ of initial total energy. Keep predictor sums separate.
2. Check initial CT agreement, primitive reconstruction, periodic
   plane positions, velocities, volume sums, cell offsets and paired
   polygons to 2 × 10⁻¹¹ on the corresponding scale. Check every
   displacement against Δt times velocity. Fixed sites must stay put.
   Both moving cases must deform, with both signs of velocity in
   the rest frame. Record extrema of |N³V − 1| and reconstruction
   fallbacks. Record intermediate plane differences after unboosting.
3. At 0 and 0.02 remove b t, M b and b·p − M|b|²/2 from boosted
   positions, momenta and energies, respectively. Match by ID to
   planes. Require [C03 geometry and all five volume-weighted
   norms](../FREEZE.md#uniform-boosts-at-163) within 2 × 10⁻¹¹ and
   10⁻⁸ respectively, using the original nonzero initial scales.
4. Report the three C03 raw and dimensionless divergence measures.
   Conservatively remap to the matched CT grid. Report signed means,
   component and vector differences, gas and magnetic energies,
   spectrum and central inversion errors. These are measurements.
   The 64³ C03 thresholds, including the 0.1 limited-face divergence
   bound, remain at their registered resolution. Keep prior failures.

## Execution

Run each Rust or Python control in its own REANA workflow with one
CPU, one thread and 2 or 1 GiB respectively. Require all controls
before both seed checks, both seeds before all three N = 8 trials
and all N = 8 decisions before the three N = 16 trials. Submit peers
concurrently. For each profile use four CPUs, four Rayon threads,
one OpenMP and BLAS thread, 8 GiB and a 5400 second time limit.

    timeout 5400 ./solver live-blast MOTION N 4

Archive complete stdout, native and archived hashes and input
identities including failures. Do not retry failed physics.
