# Why does the pressure on the same upstream face change?

Freeze the [front comparison](../front/README.md) at `8cc1f8ee3`.
Repeat all six gas-only cases through one spacing with no change to
their evolution, geometry, HLLC frame or [limits](../front/PROTOCOL.md).
Require exact recovery of every original record from START to ok.
Keep the earlier comparisons and failures, including the wider window.

## Pressure at each handoff

For the inner side of each boundary face record the opening cell
pressure C, temporal increment T (zero at the old evaluation), applied
limited spatial increment G and pressure F supplied to HLLC. Include
the solver's positivity fallbacks in the applied increments. For the
new mesh also measure the conservative endpoint pressure minus C,
denoted A. Match the next old evaluation by persistent inner and outer
labels on the same geometry. Check area, separation, consumed pressure
and integration time to 10⁻¹⁰ in h², h, pressure and h/s units. Retain
any inter-step pressure difference I separately. Require closure per
face to 10⁻¹⁰ in pressure units and verify the weighted means against
the archived inner pressure errors.

    F = C + T + G
    F(next old) − F(new) = A − T + I + G(next old) − G(new)

Use face area weights at fixed time, independent of the two timesteps.
For the first handoff and every subsequent one with upstream faces,
retain all terms and compare the pressure against E, the pressure
recovered from the exact conserved cell averages on that geometry.
Separate E minus the volume average of pressure (unresolved kinetic
energy) from the geometric difference between that volume average
and the exact face pressure. At the first handoff call a contribution
dominant only if it has the sign of the jump and exceeds half the sum
of absolute contributions on each of the six tiles. Report the first
reversed upstream stage as in [the timing check](../front/TIMING.md).

## Independent flux tests

Change only the inner pressure on the same face and sum over the
resolved patches before taking absolute errors. Test four inputs

* C + G removes temporal prediction.
* C + T removes spatial extrapolation.
* E + G supplies exact conservative cell pressure with the live slope.
* (C + T) × P / E supplies the exact patch-to-cell pressure ratio with
  the live stage pressure. P is the exact pressure on each patch.

If a trial pressure is nonpositive count and retain the live face for
that trial and exclude the affected comparison from passing. Check
the exact centre with exact ratio recovers the existing exact pressure
substitution and the unchanged face recovers the live mass flux within
10⁻¹⁰ in h² units. Retain the same [strata and four windows](../front/PROTOCOL.md)
and 20% signed and absolute error reductions on every tile. Show the
upstream and pooled comparisons, including failed screens. The last
two tests require the known solution and can only locate sensitivity.

Before the six concurrent REANA profiles run separate concurrent
controls for the jump, geometry, normal solver, observer restart,
one-side replacements and the pressure decomposition and ratios.
Request four CPUs and 4 GiB each, four Rayon workers and one thread
each for BLAS, OpenMP and Rust tests. No new physical qualification
or default change follows from these diagnostic replays.
