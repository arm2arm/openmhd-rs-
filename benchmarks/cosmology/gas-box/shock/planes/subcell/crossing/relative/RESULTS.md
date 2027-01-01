# A moving shock boundary recovers most of the missing kinetic variance

**Keep this as a diagnostic.** The jump model recovers 96.42–97.92% of
the exact kinetic variance at half crossing. The original linear
velocity carries 14.54–15.01%. The conservative remap reduces the
summed absolute work error by 52.13–84.17% across all 24 comparisons.
Even the separate trial that changes only the native pressure cuts
work error by 16.83–25.19%.

Neither result clears the [registered requirements](PROTOCOL.md).
The remap changes entropy in persistent material and needs more
energy transfer than the original nodal pressure work can supply.
The guarded pressure correction increases heat and pressure profile
errors in every comparison. The [verdict](rows/verdict.json) blocks
feedback on all three resolutions and both clocks.

## What supplies the extra variance?

The earlier [material entropy estimate](../RESULTS.md) kept each
layer's linear velocity budget and increased work error by 3.74–5.27%.
In the new [fit](jump.py), the largest initial pressure drop selects
ten neighbouring mass intervals. The downstream fraction is measured
once. The inferred mass flux advances the same boundary through two
successive crossings. The relative velocity comes from the shock
jump conditions and the total observed patch energy. Every refit
uses the current measured volume, momentum, total energy and upstream
volume. Neither the exact front nor the exact shock strength enters
the fit.

Within a layer the kinetic energy of two streams exceeds that of
their mean by g(1−g)(uᵤ−uᴅ)²/2 per unit mass, where g is its downstream
mass fraction. Representing the sharper velocity jump redistributes
energy across the patch. Kinetic energy increases by 0.00055–0.00383
in box energy units and heat decreases by the same amount. The largest
absolute residual across the jump, conservation, guarded impulse and
original-score checks is 2.11 × 10⁻¹⁵. The inferred boundary remains
between 0.034 layers behind and 0.008 layers ahead of the exact one.

## Work and profile errors

The entries below are reductions in the sum of absolute work errors
over the whole measured mass, relative to the native history. Each
range includes both sides, both successive crossings and both rates.
The windows start at t = 1/16 and last 1/N. The shorter duration on
finer grids limits comparisons of absolute error across resolutions.

| Layers | Midpoint variance as fraction of exact | Remap | Frozen jump transport | Guarded pressure |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 96.52–97.92% | 71.23–84.17% | 86.03–88.67% | 23.03–25.19% |
| 128 | 96.48–97.73% | 65.60–73.97% | 77.62–78.68% | 20.14–21.40% |
| 256 | 96.42–97.79% | 52.13–60.76% | 62.45–64.72% | 16.83–17.42% |

Frozen transport integrates a single velocity, pressure and energy
flux at each shared mass boundary, splitting at the predicted crossing
time. These fluxes reproduce the change in each layer when the old
jump states are held fixed. The remap then matches the newly observed
patch moments. The difference between the two work columns includes
the changes of those states. This replay never advances the native
solver with a modified pressure.

| Material profile | Conservative remap | Guarded pressure on native geometry |
| --- | ---: | ---: |
| Density | 64.34–76.45% lower error | Unchanged |
| Velocity | 76.25–85.29% lower error | Unchanged |
| Specific internal energy | 21.70–39.91% lower error | 0.056–0.150% higher error |
| Pressure | 48.04–66.06% lower error | 0.018–0.053% higher error |

These are separate representations. The pressure trial leaves the
native density and velocity unchanged and replaces only the heat
increment for the measured step when its guards allow it. Both
profile increases exceed the 10⁻¹² absolute allowance on every
individual crossing.

## Why the improved work cannot be fed back

* **Face transfers.** Accumulating each layer's remap differences
  gives equal and opposite transfers on internal patch faces. They
  sum to zero at the outer edge. For each crossing, the maximum
  discrepancy between the required energy transfer and u_face δI at
  the native midpoint velocity ranges from 2.07 × 10⁻⁵ to 1.70 × 10⁻⁴.
  The registered allowance is 10⁻¹². The field `power_error` is this
  absolute work difference in energy units. It tests a pressure-only
  interpretation of the remap. It does not indicate a conservation
  failure in the original collision.
* **Entropy.** Newly shocked gas gains entropy on every transition.
  Refitting lowers the inferred entropy of persistent upstream gas on
  1,202 of 2,304 transitions and downstream gas on 1,108. The upstream
  violation occurs in all 24 comparisons and the downstream one in
  12. The mixed reversible floor fails on 11,026 layer steps across
  the ten-layer patches. These are measurements of the reconstructed
  states. The native trajectories still pass their balance checks.
* **Pressure limits.** On the 2,304 true shock transitions, 1,492
  corrections pass. The pressure bracket rejects 798 and the thermal
  floor rejects two. The predicted front misses the interval 12 times.
  Six additional pressure changes occur one interval downstream.
  Error on the true interval falls by 56.87–61.91%, while the rest
  ranges from a 0.26% improvement to a 0.20% regression. During the
  last quarter the guarded improvement is only 0–1.51%.

A next isolated test should carry the two material entropies and the
relative kinetic energy forward using the measured boundary fluxes,
without resetting the interior from the next observed frame. It must
show where the extra energy transfer comes from and retain the same
thermodynamic and work limits. No live step is justified yet.

## Scope

All four manufactured controls and all six archived histories passed
their input and numerical consistency checks. The final REANA workflow
scored 1,152 native transitions in 1,158 frames. The case files retain
the per-side, per-interval and quarter-phase results. The two exact
crossings and both uniform translations closed within 2.85 × 10⁻¹⁴.
The earlier [sparse](../../RESULTS.md) and [dense](../RESULTS.md)
failures stand. The [expanding trial](../../../inertia/RESULTS.md)
still misses the radius and total heat limits. This isolated gas
diagnostic omits cosmological expansion, gravity and magnetic fields.

[Inputs, commands, workflow IDs and receipts](REPLAY.md)
