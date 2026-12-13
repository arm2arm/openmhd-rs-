# Fixed smoothing and finer spatial sampling

The [previous tests](../RESULTS.md#gas-reconstruction-on-the-same-layer-force)
lost pressure at 8³ and ended below the adiabatic thermal bound at 16³.
Both face policies failed despite time refinement. Measure resolution
dependence with a short, isolated plane-symmetric calculation. No policy
is eligible for a full cosmological run on this evidence.

Use `27553dae41` for all four independent Newton cases. Test 32³ cells
and 32³ particles, each of Drift and limited linear with 192 and 384
steps. Use [the same initialization](INFALL.md), box, zero field,
integrated layer potential, gas volume averages, face work, softening
ε = 1/16, dimensionless units, γ = 5/3 and final a = 0.625. Gas and
particle sampling change together. Both forces still assume uniform
transverse layers. None of these cases uses TreePM.

Run the four release test suites on the frozen source, including the
new 32-plane potential derivative and force tests. Then give each case
24 distinct Newton cores with one Rayon team and serial BLAS. Stop
each at two thirds of its original clock, step 128 or 256. Write a
rolling checkpoint every 24 steps and at the stop. Require all four
partial histories to pass the following controls before continuing.

- Reject nonpositive states, lost symmetry or failed CFL immediately.
  Verify the time grid and require finite samples, component mass
  errors, net force, net momentum, potential identity, summed face mass
  residual and summed kick residual each below 10⁻¹⁰.
- Keep summed absolute work discrepancy and absolute error in the
  accounting of expansion and total energy below 10⁻¹¹. There is no
  original 32³ TreePM sheet for a relative comparison. Require the peak
  expansion-adjusted energy error below 0.1% of initial gas energy.
- At the last a ≤ 0.3125 require both the mean absolute density
  contrast error and the particle RMS displacement error in cell units
  below 0.1 against the independent single-stream map.

Resume each stop in a fresh directory, keep the same checks and
require a reversal after the early sample, positive compression relative
to the initial peak, and final central K/K₀ ≥ 1.05. Within each
reconstruction require |Δa| below 0.02 for the first reversal and relative
peak density change below 3% under time refinement. At 192 steps repeat
from step 96 on twelve threads and compare every later sample and the
final checkpoint bytes. Keep any failed history. Record early central
heating, all plane minima and the minimum total thermal energy divided
by that required to preserve initial entropy. Even if the other tests
pass, keep any decrease below one by more than 10⁻¹⁰ as an unresolved
physical warning. Compare density, entropy and reversal directly with
16³. An isolated positive result cannot establish spatial convergence,
the location of a physical shock, or the accuracy of 3D gravity.
